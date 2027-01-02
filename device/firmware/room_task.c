/*
 * The demo's task on a board: joins the distance sensor, the radio, room_board.c and the prediction (dyne#618, dyne#697).
 *
 * Not ESP-IDF code of its own project: dyne's firmware takes it in (node-esp32/build.ps1 -App <this folder>,<the folder above>;
 * what may be called is in dyne's node-esp32/main/dyne_app.h). One task does everything, because room_board.c is not safe for two.
 *
 *   every frame of the sensor    rb_frame; the evidence for every other owner to its board; rb_says to the PC
 *   every message                rb_hear
 *   every 65 ms                  rb_tick, rb_cells, and the cells to the prediction (dyne_input_put), if it runs
 *   every second                 a report, dyne/node/<id>/room: numbers since "zero", times as [count, half below, 99 % below, largest] in us
 *
 * Settings, all in one command on dyne/ctl/<id>; what is left out keeps its value:
 *   {"cmd":"room", "board":0..6, "x":m, "y":m, "height":m, "yaw":degrees, "low":m, "high":m, "map":0..7,
 *    "peers":["ip:port" or null, ... seven], "pc":"ip:port", "made_up":false, "load":0, "on":true, "zero":true}
 *   map      how the sensor is mounted: +1 its rows are upside down, +2 its columns are reversed, +4 rows and columns are exchanged
 *            (in this order: first +4, then the others). Needed: row 0 lowest, column 0 first in the sense of a growing angle
 *   peers    the boards 0 to 6 at their own port; this task uses the port two after it. The board's own entry is not used
 *   made_up  frames without a sensor, 15 per second, for measuring
 *   load     so many more messages of the longest kind per second to the peers in turn, for measuring; nobody uses them
 *
 * On the radio every message of this task has 8 bytes before it: the sender's synchronised time in us (0: it has none).
 * Written by an AI assistant (Claude Code), 2027-01-02.
 */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"

#include "dyne_app.h"
#include "dyne_input.h"
#include "dyne_node.h"
#include "dyne_sense.h"
#include "dyne_timesync.h"

#include "room_board.h"

#define PORT_OFFSET 2
#define TICK_US 65000
#define STAMP 8
#define LOAD 'L'
#define SENDERS (RB_BOARDS + 1) /* the boards, then the PC */

static const char *TAG = "room";

typedef struct {
    bool on, made_up;
    int board, map;
    float x, y, height, yaw, low, high;
    struct sockaddr_in peer[RB_BOARDS], pc; /* port 0: not there */
    uint32_t load, number;                  /* number: of this setting, so that the task sees a new one */
    uint32_t zero;
} room_cfg;

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;
static room_cfg s_given = { .board = -1, .height = 0.1f, .low = 0.04f, .high = 0.40f }; /* written by the MQTT task */

/* A time's distribution: 128 steps of `width` us, the last one for everything above */
typedef struct { uint32_t width, n, max, bin[128]; } spread;

static void spread_add(spread *s, int64_t us)
{
    uint32_t v = us < 0 ? 0 : us > 0x7FFFFFFF ? 0x7FFFFFFF : (uint32_t)us;
    s->bin[v / s->width < 127 ? v / s->width : 127]++;
    s->n++;
    if (v > s->max) s->max = v;
}

/* The upper end of the step below which `part` of all lie; the largest value, if that is less or the last step */
static uint32_t spread_at(const spread *s, double part)
{
    uint32_t sum = 0;
    for (int i = 0; i < 127; i++) {
        sum += s->bin[i];
        if (s->n > 0 && sum >= part * s->n) return (i + 1) * s->width < s->max ? (i + 1) * s->width : s->max;
    }
    return s->max;
}

static struct {
    uint32_t frames, skipped, other_size;      /* of the sensor; frames that are not 8 x 8 */
    uint32_t sent[RB_BOARDS], failed;          /* evidence per owner; messages the network did not take */
    uint32_t heard[SENDERS], foreign;          /* used and not used alike, by sender; what is not of this task */
    uint32_t load_sent[RB_BOARDS], load_heard[RB_BOARDS];
    uint32_t ticks, given, refused;            /* cells given to the prediction; not taken by it */
    spread frame, tick, delay, age;            /* rb_frame with sending; rb_tick with rb_cells; under way; the frame at a tick */
} st;

static room_cfg cfg;
static rb_board s_room;
static double s_cells[RB_CELLS];
static int s_sock = -1;

static void zero(void)
{
    memset(&st, 0, sizeof(st));
    st.frame.width = st.tick.width = 100;
    st.delay.width = 1000;
    st.age.width = 2000;
}

static bool address(const cJSON *v, struct sockaddr_in *out)
{
    memset(out, 0, sizeof(*out));
    char ip[24];
    int port = 0;
    if (cJSON_IsNull(v)) return true;
    if (!cJSON_IsString(v) || sscanf(v->valuestring, "%23[^:]:%d", ip, &port) != 2 || port < 1 || port > 65535 - PORT_OFFSET) return false;
    out->sin_family = AF_INET;
    out->sin_addr.s_addr = inet_addr(ip);
    out->sin_port = htons((uint16_t)port);
    return true;
}

static void send_to(const struct sockaddr_in *to, int offset, const uint8_t *m, int n, uint32_t *count)
{
    uint8_t b[STAMP + RB_MESSAGE];
    int64_t now = dyne_time_now_us();
    if (to->sin_port == 0 || s_sock < 0) return;
    memcpy(b, &now, STAMP);
    memcpy(b + STAMP, m, (size_t)n);
    struct sockaddr_in at = *to;
    at.sin_port = htons((uint16_t)(ntohs(at.sin_port) + offset));
    if (sendto(s_sock, b, (size_t)(STAMP + n), 0, (struct sockaddr *)&at, sizeof(at)) == STAMP + n) (*count)++;
    else st.failed++;
}

static void turned(const int16_t *d, const uint8_t *s, int map, int16_t mm[64], uint8_t status[64])
{
    for (int row = 0; row < 8; row++)
        for (int col = 0; col < 8; col++) {
            int r = map & 1 ? 7 - row : row, c = map & 2 ? 7 - col : col;
            int from = map & 4 ? c * 8 + r : r * 8 + c;
            mm[row * 8 + col] = d[from];
            status[row * 8 + col] = s[from];
        }
}

static void frame(const int16_t *d, const uint8_t *s)
{
    int16_t mm[64];
    uint8_t status[64], m[RB_MESSAGE];
    int64_t t0 = esp_timer_get_time();
    turned(d, s, cfg.map, mm, status);
    rb_frame(&s_room, mm, status);
    for (int owner = 0; owner < RB_OWNERS; owner++) {
        int n = rb_evidence_for(&s_room, owner, m);
        if (n > 0) send_to(&cfg.peer[owner], PORT_OFFSET, m, n, &st.sent[owner]);
    }
    uint32_t to_pc = 0;
    int n = rb_says(&s_room, m);
    if (n > 0) send_to(&cfg.pc, 0, m, n, &to_pc);
    spread_add(&st.frame, esp_timer_get_time() - t0);
    st.frames++;
}

static void hear(void)
{
    uint8_t b[STAMP + RB_MESSAGE + 1];
    for (;;) {
        int n = recvfrom(s_sock, b, sizeof(b), MSG_DONTWAIT, NULL, NULL);
        if (n < 0) return;
        const uint8_t *m = b + STAMP;
        if (n < STAMP + RB_HEAD || n > STAMP + RB_MESSAGE || (m[0] != 'R' && m[0] != LOAD) || m[2] >= (m[0] == LOAD ? RB_BOARDS : SENDERS)) {
            st.foreign++;
            continue;
        }
        int64_t then, now = dyne_time_now_us();
        memcpy(&then, b, STAMP);
        if (then > 0 && now > 0) spread_add(&st.delay, now - then);
        if (m[0] == LOAD) { st.load_heard[m[2]]++; continue; }
        st.heard[m[2]]++;
        (void)rb_hear(&s_room, m, n - STAMP); /* it counts what it leaves out */
    }
}

static void tick(int64_t newest)
{
    int64_t t0 = esp_timer_get_time();
    rb_tick(&s_room);
    int n = rb_cells(&s_room, s_cells);
    spread_add(&st.tick, esp_timer_get_time() - t0);
    st.ticks++;
    uint32_t places, each;
    if (newest == 0 || !dyne_input_wanted(&places, &each)) return;
    spread_add(&st.age, t0 - newest);
    if (each == 9 && (int)(places * each) == n && dyne_input_put(0, places, each, s_cells, newest) == 0) st.given++;
    else st.refused++;
}

static int list(char *js, int at, int cap, const char *name, const uint32_t *v, int n)
{
    at += snprintf(js + at, (size_t)(cap - at), ",\"%s\":[", name);
    for (int i = 0; i < n && at < cap; i++) at += snprintf(js + at, (size_t)(cap - at), i ? ",%u" : "%u", (unsigned)v[i]);
    return at < cap ? at + snprintf(js + at, (size_t)(cap - at), "]") : at;
}

static void report(void)
{
    static char js[1024];
    char sub[32];
    const int cap = sizeof(js);
    int at = snprintf(js, (size_t)cap, "{\"board\":%d,\"frames\":%u,\"skipped\":%u,\"other_size\":%u,\"failed\":%u,\"foreign\":%u,\"ticks\":%u,\"given\":%u,\"refused\":%u",
                      cfg.board, (unsigned)st.frames, (unsigned)st.skipped, (unsigned)st.other_size, (unsigned)st.failed, (unsigned)st.foreign,
                      (unsigned)st.ticks, (unsigned)st.given, (unsigned)st.refused);
    const uint32_t room[4] = { s_room.taken, s_room.old, s_room.bad, s_room.missed };
    at = list(js, at, cap, "sent", st.sent, RB_BOARDS);
    at = at < cap ? list(js, at, cap, "heard", st.heard, SENDERS) : at;
    at = at < cap ? list(js, at, cap, "load_sent", st.load_sent, RB_BOARDS) : at;
    at = at < cap ? list(js, at, cap, "load_heard", st.load_heard, RB_BOARDS) : at;
    at = at < cap ? list(js, at, cap, "room", room, 4) : at; /* used, old, bad, missed: since the setting */
    const struct { const char *name; const spread *s; } times[] = { { "frame_us", &st.frame }, { "tick_us", &st.tick }, { "delay_us", &st.delay }, { "age_us", &st.age } };
    for (int i = 0; i < 4 && at < cap; i++) {
        const uint32_t v[4] = { times[i].s->n, spread_at(times[i].s, 0.5), spread_at(times[i].s, 0.99), times[i].s->max };
        at = list(js, at, cap, times[i].name, v, 4);
    }
    if (at < cap - 1) at += snprintf(js + at, (size_t)(cap - at), "}");
    if (at >= cap) { ESP_LOGE(TAG, "the report is too long"); return; }
    snprintf(sub, sizeof(sub), "node/%d/room", dyne_node_id());
    dyne_mqtt_pub_bin(sub, js, at, 1, 8192);
}

static bool set_up(void)
{
    const float degree = (float)(M_PI / 180.0);
    if (!rb_init(&s_room, cfg.board, cfg.x, cfg.y, cfg.height, cfg.yaw * degree)) return false;
    s_room.low = cfg.low;
    s_room.high = cfg.high;
    /* all 64 zones, and nothing of the frames on MQTT */
    static const char all[] = "{\"cmd\":\"range\",\"en\":true,\"res\":8,\"hz\":15,\"row\":-1,\"flip\":false,\"pub_every\":0}";
    cJSON *r = cJSON_ParseWithLength(all, sizeof(all) - 1);
    if (r && !cfg.made_up) dyne_range_on_ctl("range", r);
    cJSON_Delete(r);
    return true;
}

static void room_task(void *arg)
{
    (void)arg;
    static dyne_range_frame_t f;
    uint32_t seen = 0, load_number = 0, load_turn = 0;
    int64_t next_tick = 0, next_report = 0, next_made = 0, next_load = 0, newest = 0;
    bool ready = false;
    zero();
    for (;;) {
        portENTER_CRITICAL(&s_mux);
        bool changed = s_given.number != cfg.number, clear = s_given.zero != cfg.zero;
        cfg = s_given;
        portEXIT_CRITICAL(&s_mux);
        int64_t now = esp_timer_get_time();
        if (clear) zero();
        if (changed) {
            ready = cfg.on && set_up();
            if (cfg.on && !ready) ESP_LOGE(TAG, "there is no board %d in the room", cfg.board);
            newest = 0;
            next_tick = next_report = next_made = next_load = now;
        }
        if (!ready) { vTaskDelay(pdMS_TO_TICKS(50)); continue; }
        if (s_sock < 0) {
            struct sockaddr_in me;
            memset(&me, 0, sizeof(me));
            me.sin_family = AF_INET;
            me.sin_port = htons((uint16_t)(CONFIG_DYNE_UDP_PORT + PORT_OFFSET));
            me.sin_addr.s_addr = htonl(INADDR_ANY);
            s_sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
            if (s_sock < 0 || bind(s_sock, (struct sockaddr *)&me, sizeof(me)) != 0) {
                if (s_sock >= 0) close(s_sock);
                s_sock = -1;
                ESP_LOGE(TAG, "the port is in use");
                vTaskDelay(pdMS_TO_TICKS(1000));
                continue;
            }
        }
        uint32_t left_out = 0;
        if (cfg.made_up) {
            if (now >= next_made) {
                static int16_t d[64];
                static uint8_t s[64];
                /* something at another distance in every column, and it moves: evidence for as many areas as the sensor reaches */
                for (int i = 0; i < 64; i++) { d[i] = (int16_t)(600 + (i % 8 * 400 + st.frames * 10) % 2600); s[i] = 5; }
                newest = now;
                frame(d, s);
                next_made += 1000000 / 15;
                if (next_made < now) next_made = now;
            }
        } else if (dyne_range_take(&f, &seen, &left_out)) {
            st.skipped += left_out;
            if (f.count == 64) { newest = f.t_local_us; frame(f.d_mm, f.st); } else st.other_size++;
        }
        hear();
        if (now >= next_tick) {
            tick(newest);
            next_tick = next_tick + TICK_US < now ? now : next_tick + TICK_US;
        }
        for (int k = 0; cfg.load > 0 && now >= next_load && k < 20; k++) {
            uint8_t m[RB_MESSAGE] = { LOAD, 0, (uint8_t)cfg.board, 0 };
            load_number++;
            memcpy(m + 4, &load_number, 4);
            for (int tries = 0; tries < RB_BOARDS; tries++) {
                load_turn = (load_turn + 1) % RB_BOARDS;
                if ((int)load_turn != cfg.board && cfg.peer[load_turn].sin_port != 0) {
                    send_to(&cfg.peer[load_turn], PORT_OFFSET, m, RB_MESSAGE, &st.load_sent[load_turn]);
                    break;
                }
            }
            next_load += 1000000 / cfg.load;
        }
        if (next_load < now - 100000) next_load = now; /* what could not be sent in time is left out, not made up for */
        if (now >= next_report) { report(); next_report = now + 1000000; }
        vTaskDelay(pdMS_TO_TICKS(2));
    }
}

void dyne_app_start(void)
{
    if (xTaskCreate(room_task, "room", 6144, NULL, 3, NULL) != pdPASS) ESP_LOGE(TAG, "no memory for the task");
}

static void number(const cJSON *root, const char *name, float *v)
{
    const cJSON *x = cJSON_GetObjectItem(root, name);
    if (cJSON_IsNumber(x) && isfinite(x->valuedouble)) *v = (float)x->valuedouble;
}

static void flag(const cJSON *root, const char *name, bool *v)
{
    const cJSON *x = cJSON_GetObjectItem(root, name);
    if (cJSON_IsTrue(x)) *v = true;
    else if (x) *v = false;
}

bool dyne_app_on_ctl(const char *cmd, const cJSON *root)
{
    if (strcmp(cmd, "room") != 0) return false;
    room_cfg c = s_given; /* (only this task writes it) */
    float board = (float)c.board, map = (float)c.map, load = (float)c.load;
    number(root, "board", &board);
    number(root, "x", &c.x);
    number(root, "y", &c.y);
    number(root, "height", &c.height);
    number(root, "yaw", &c.yaw);
    number(root, "low", &c.low);
    number(root, "high", &c.high);
    number(root, "map", &map);
    number(root, "load", &load);
    flag(root, "made_up", &c.made_up);
    flag(root, "on", &c.on);
    bool good = board >= -1.0f && board < RB_BOARDS && map >= 0.0f && map < 8.0f && load >= 0.0f && load <= 2000.0f;
    const cJSON *pc = cJSON_GetObjectItem(root, "pc"), *peers = cJSON_GetObjectItem(root, "peers");
    if (pc) good &= address(pc, &c.pc);
    if (peers) {
        good &= cJSON_IsArray(peers) && cJSON_GetArraySize(peers) == RB_BOARDS;
        for (int i = 0; good && i < RB_BOARDS; i++) good &= address(cJSON_GetArrayItem(peers, i), &c.peer[i]);
    }
    char sub[32];
    snprintf(sub, sizeof(sub), "node/%d/room/ack", dyne_node_id());
    dyne_mqtt_pub_bin(sub, good ? "{\"ok\":true}" : "{\"ok\":false}", good ? 11 : 12, 1, 8192);
    if (!good) return true;
    c.board = (int)board;
    c.map = (int)map;
    c.load = (uint32_t)load;
    const cJSON *clear = cJSON_GetObjectItem(root, "zero");
    if (cJSON_IsTrue(clear)) c.zero++;
    /* (a command that only sets the numbers to 0 does not start the map again) */
    if (!clear || cJSON_GetArraySize(root) > 2) c.number++;
    portENTER_CRITICAL(&s_mux);
    s_given = c;
    portEXIT_CRITICAL(&s_mux);
    return true;
}
