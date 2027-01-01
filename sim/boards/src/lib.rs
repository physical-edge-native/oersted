//! Six boards per episode, each with its area of the room, that exchange cells once per step; what a neighbour sends is used one step
//! later. Called from `sim/boards.py`. Written by an AI assistant (Claude Code), 2027-01-01.
use std::ptr::null;

use motion_actor::{Area, Board, Setting};

const NX: usize = 14;
const NY: usize = 9;
const CELLS: usize = NX * NY * 9;
const AHEAD_MS: [i32; 4] = [500, 1000, 1500, 2000];

fn area(k: usize, whole: bool) -> Area {
    if whole {
        return Area { x: 0, y: 0, w: NX, h: NY };
    }
    let (x, w) = [(0, 5), (5, 4), (9, 5)][k % 3];
    let (y, h) = [(0, 5), (5, 4)][k / 3];
    Area { x, y, w, h }
}

fn touch(a: usize, b: usize) -> bool {
    a != b && (a % 3).abs_diff(b % 3) <= 1
}

type Sent = Option<Vec<u8>>;

struct Room {
    boards: Vec<Box<Board>>,
    near: Vec<Vec<usize>>,
    sent: Vec<Vec<Sent>>, // [receiver][link], from the step before
}

pub struct Rooms {
    rooms: Vec<Room>,
    step: u32,
    limit: u32,
    /// One board for the whole room, to see what the borders do.
    whole: bool,
    /// Of 1000 messages so many come too late for their step and are used in the next one.
    late: u32,
    draw: u64,
    /// Steps until there is an earlier picture to compare with; they are not counted.
    back: u32,
    /// board steps, board steps that left a patch over, board steps with a shift too old to use, such patches
    count: [u64; 4],
}

/// Cells of the area `a` in a picture of the whole room.
fn cut(a: Area, room: &[u8]) -> Vec<u8> {
    (a.y * 3..(a.y + a.h) * 3).flat_map(|y| room[y * NX * 3 + a.x * 3..y * NX * 3 + (a.x + a.w) * 3].iter().copied()).collect()
}

/// # Safety
/// The pointer is given back to [`boards_step`] and [`boards_count`] only, and lives until the program ends.
#[no_mangle]
pub extern "C" fn boards_new(episodes: usize, step_ms: i32, back: usize, oldest: u32, oldest_shift: u32, limit: u32, whole: bool, late: u32) -> *mut Rooms {
    let n = if whole { 1 } else { 6 };
    let set = Setting { room: (NX, NY), back, step_ms, oldest, oldest_shift };
    let room = || {
        let near: Vec<Vec<usize>> = (0..n).map(|a| (0..n).filter(|&b| touch(a, b)).collect()).collect();
        let boards = (0..n)
            .map(|a| {
                let mut b = Box::new(Board::EMPTY);
                let areas: Vec<Area> = near[a].iter().map(|&b| area(b, whole)).collect();
                assert!(b.start(set, area(a, whole), &areas, 0), "the solver refuses the setting");
                b
            })
            .collect();
        let sent = near.iter().map(|n| n.iter().map(|_| None).collect()).collect();
        Room { boards, near, sent }
    };
    Box::into_raw(Box::new(Rooms { rooms: (0..episodes).map(|_| room()).collect(), step: 0, limit, whole, late, draw: 0x9E37_79B9_7F4A_7C15, back: back as u32, count: [0; 4] }))
}

/// # Safety
/// `cells` has episodes x 1134 bytes, `out` episodes x 4 x 1134.
#[no_mangle]
pub unsafe extern "C" fn boards_step(all: *mut Rooms, cells: *const u8, out: *mut u8) {
    step_all(all, cells, null(), null(), out, false)
}

/// As [`boards_step`], with messages that are lost and boards that are off, and every board's prediction on its own.
///
/// # Safety
/// `arrive` has episodes x 6 x 6 bytes, 0 where the receiver (first) does not get what the sender (second) sends in this step; `on` has
/// episodes x 6 bytes, 0 for a board that is off; `out` has episodes x 6 x 4 x 1134 bytes.
#[no_mangle]
pub unsafe extern "C" fn boards_step_lossy(all: *mut Rooms, cells: *const u8, arrive: *const u8, on: *const u8, out: *mut u8) {
    step_all(all, cells, arrive, on, out, true)
}

unsafe fn step_all(all: *mut Rooms, cells: *const u8, arrive: *const u8, on: *const u8, out: *mut u8, apart: bool) {
    let all = &mut *all;
    let n = all.rooms.len();
    let parts = if apart { 6 } else { 1 };
    let (cells, out) = (std::slice::from_raw_parts(cells, n * CELLS), std::slice::from_raw_parts_mut(out, n * parts * 4 * CELLS));
    let get = |p: *const u8, i: usize| p.is_null() || *p.add(i) != 0;
    let step = all.step;
    for (e, room) in all.rooms.iter_mut().enumerate() {
        let mut fresh: Vec<Vec<Sent>> = room.near.iter().map(|x| x.iter().map(|_| None).collect()).collect();
        // every board's picture first, then the cells to its neighbours, then the search: as the boards do it by the clock
        for a in (0..room.boards.len()).filter(|a| get(on, e * 6 + a)) {
            assert!(room.boards[a].begin(step, &cut(area(a, all.whole), &cells[e * CELLS..(e + 1) * CELLS])));
        }
        for a in (0..room.boards.len()).filter(|a| get(on, e * 6 + a)) {
            for (l, &to) in room.near[a].iter().enumerate() {
                let mut buffer = vec![0u8; CELLS];
                let k = room.boards[a].cells_for(l, &mut buffer);
                buffer.truncate(k);
                let back = room.near[to].iter().position(|&x| x == a).unwrap();
                if get(arrive, e * 36 + to * 6 + a) {
                    fresh[to][back] = Some(buffer);
                }
            }
        }
        let ahead = &mut out[e * parts * 4 * CELLS..(e + 1) * parts * 4 * CELLS];
        ahead.fill(0);
        for a in (0..room.boards.len()).filter(|a| get(on, e * 6 + a)) {
            let b = &mut room.boards[a];
            for l in 0..room.near[a].len() {
                if let Some(c) = &room.sent[a][l] {
                    b.take_cells(l, step - 1, c); // refused if this step's came in time in the step before: nothing newer then
                }
                all.draw ^= all.draw << 13;
                all.draw ^= all.draw >> 7;
                all.draw ^= all.draw << 17;
                if all.draw % 1000 >= all.late as u64 {
                    if let Some(c) = &fresh[a][l] {
                        assert!(b.take_cells(l, step, c), "a message does not fit");
                    }
                }
            }
            let (_, left) = b.search(all.limit);
            if step >= all.back {
                let waiting = b.waiting() as u64;
                all.count[0] += 1;
                all.count[1] += (left > 0) as u64;
                all.count[2] += (waiting > 0) as u64;
                all.count[3] += waiting;
            }
            for (h, &ms) in AHEAD_MS.iter().enumerate() {
                let at = (if apart { a * 4 } else { 0 } + h) * CELLS;
                b.predict(ms, &mut ahead[at..at + CELLS]); // the larger value stays
            }
        }
        room.sent = fresh;
    }
    all.step += 1;
}

/// # Safety
/// `out` has 4 numbers.
#[no_mangle]
pub unsafe extern "C" fn boards_count(all: *const Rooms, out: *mut u64) {
    std::slice::from_raw_parts_mut(out, 4).copy_from_slice(&(*all).count);
}
