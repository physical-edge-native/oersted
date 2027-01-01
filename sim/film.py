"""One episode of the simulated chain as a film: the room on the left, what the boards know on the right. Real time.

    ERG=path/to/erg MUJOCO_GL=osmesa python sim/film.py OUT.mp4 --seed 130 --episode 40 [--plain]

--plain: the same scene without prediction and without the rule: erg stops only for what is in its way now.
Everything is simulated, and every picture says so. erg's legs collide with the floor only; the person and the things are drawn where the
simulation has them. Needs ffmpeg and Pillow. Written by an AI assistant (Claude Code), 2027-01-01."""
import argparse
import math
import subprocess

import mujoco
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

import body as B
import correct
import person as P
import walk
import world as w

WIDE, HIGH, LEFT = 1280, 720, 720
SCALE = 124                                                     # pixels per metre in the map
X0, Y0 = LEFT + 20, 150


def scene():
    """erg's model with its collision shapes, and the room's things as bodies that are put in place for every picture."""
    spec = mujoco.MjSpec.from_file(str(B.E.robot.MODEL_PATH))
    spec.visual.global_.offwidth, spec.visual.global_.offheight = LEFT, HIGH
    spec.visual.headlight.ambient, spec.visual.headlight.diffuse = [0.45] * 3, [0.45] * 3
    world, kind = spec.worldbody, mujoco.mjtGeom
    for g in spec.geoms:
        g.rgba = [0.75, 0.73, 0.68, 1] if g.name == "floor" else [0.15, 0.35, 0.75, 1]
    world.add_light(pos=[2, 1.3, 4], dir=[0, 0, -1], diffuse=[0.5] * 3)
    free = dict(contype=0, conaffinity=0)
    for x, y, a, b in ((w.NX * 0.05, -0.02, 2.1, 0.02), (w.NX * 0.05, 2.72, 2.1, 0.02), (-0.02, 1.35, 0.02, 1.35)):
        world.add_geom(type=kind.mjGEOM_BOX, pos=[x, y, 0.06], size=[a, b, 0.06], rgba=[0.9, 0.9, 0.88, 1], **free)
    for x, y, _ in walk.SIX + [walk.SEVENTH]:
        world.add_geom(type=kind.mjGEOM_BOX, pos=[x, y, 0.05], size=[0.03, 0.03, 0.05], rgba=[0.1, 0.6, 0.3, 1], **free)

    def thing(name, *shapes):
        b = world.add_body(name=name, mocap=True)
        for t, pos, size, colour in shapes:
            b.add_geom(type=t, pos=pos, size=size, rgba=colour, **free)
    brown, grey, cloth, skin = [0.72, 0.53, 0.32, 1], [0.45, 0.42, 0.40, 1], [0.55, 0.25, 0.25, 1], [0.85, 0.68, 0.55, 1]
    thing("box", (kind.mjGEOM_BOX, [0, 0, 0.15], [w.BOX[0], w.BOX[1], 0.15], brown))
    c = P.CHAIR
    thing("chair", (kind.mjGEOM_BOX, [0, 0, 0.43], [c + 0.02, c + 0.02, 0.02], brown), (kind.mjGEOM_BOX, [0, c, 0.65], [c, 0.015, 0.2], brown),
          *((kind.mjGEOM_CYLINDER, [a * c, b * c, 0.21], [P.CHAIR_LEG, 0.21, 0], brown) for a in (1, -1) for b in (1, -1)))
    thing("furniture", (kind.mjGEOM_CYLINDER, [0, 0, 0.2], [0.15, 0.2, 0], grey))
    for leg in ("leg0", "leg1"):
        thing(leg, (kind.mjGEOM_CYLINDER, [0, 0, 0.4], [P.LEG, 0.4, 0], [0.25, 0.25, 0.35, 1]))
    thing("trunk", (kind.mjGEOM_CAPSULE, [0, 0, 1.08], [P.BODY, 0.2, 0], cloth), (kind.mjGEOM_SPHERE, [0, 0, 1.55], [0.11, 0, 0], skin))
    return spec.compile()


def in_room(qpos, start, zero, yaw0):
    """erg's state turned and moved to where the chain has it: it starts at `start`, heading along -x."""
    a = math.pi - yaw0
    c, s = math.cos(a), math.sin(a)
    q = qpos.copy()
    d = qpos[:2] - zero
    q[:2] = start + np.array([c * d[0] - s * d[1], s * d[0] + c * d[1]])
    turned = np.zeros(4)
    mujoco.mju_mulQuat(turned, np.array([math.cos(a / 2), 0, 0, math.sin(a / 2)]), qpos[3:7])
    q[3:7] = turned
    return q


def record(seed, n, k, plain):
    kept = []

    def watch(s):
        b, wd = s["body"], s["wd"]
        e = b.env[k]
        d, _ = wd.round_things(s["t"])
        kept.append(dict(t=s["t"], qpos=in_room(e.data.qpos, b.start[k], b.zero[k], b.zero_yaw[k]), erg=wd.erg[k].numpy().copy(), found=s["found"][k].numpy().copy(),
                         v=float(s["v"][k]), now=s["now"][k].numpy().copy(), later=s["later"][3][k].numpy().copy() if s["later"] else None, rounds=d[k].numpy().copy(),
                         trunk=wd.body_at(s["t"])[0][k].numpy().copy(), thing=wd.thing_at(s["t"])[k].numpy().copy(), chair=bool(wd.chair[k]),
                         pushed=bool(wd.moves[k] and wd.start[k] < s["t"] < wd.start[k] + wd.far[k] / wd.push[k]), gap=float(wd.gap(s["t"])[k])))
    how = {} if plain else dict(predict="constant velocity, at most 1.2 m", threshold=0.3)
    r, wd = walk.run("the same at 0.10 m/s" if plain else "rule, at 0.10 m/s", n, seed, True, furniture=True, seventh_at=walk.SEVENTH, finder=correct.Finder, body=B.Bodies, watch=watch, **how)
    return kept, bool(r["hit"][k])


def font(size):
    for name in ("DejaVuSans.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def draw(frames, plain, out, still=None):
    m = scene()
    d, r = mujoco.MjData(m), mujoco.Renderer(m, HIGH, LEFT)
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = [2.15, 1.15, 0.45], 4.7, 112, -27
    mocap = {name: m.body(name).mocapid[0] for name in ("box", "chair", "furniture", "leg0", "leg1", "trunk")}
    big, small = font(20), font(15)
    at = lambda x, y: (X0 + x * SCALE, Y0 + (2.7 - y) * SCALE)     # seen from above, as from the camera
    pipe = None if still is not None else subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDE}x{HIGH}", "-r", f"{1 / P.DT:.4f}", "-i", "-",
                                                            "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "20", str(out)], stdin=subprocess.PIPE)
    touched = False
    for i, f in enumerate(frames):
        touched |= f["gap"] <= 0
        if still is not None and i != still:
            continue
        d.qpos[:] = f["qpos"]
        gone = np.array([50.0, 50.0])
        for name, p in (("box", gone if f["chair"] else f["thing"]), ("chair", f["thing"] if f["chair"] else gone), ("furniture", f["rounds"][6]), ("leg0", f["rounds"][0]),
                        ("leg1", f["rounds"][1]), ("trunk", f["trunk"])):
            d.mocap_pos[mocap[name]] = [p[0], p[1], 0]
        mujoco.mj_forward(m, d)
        r.update_scene(d, cam)
        im = Image.new("RGB", (WIDE, HIGH), (250, 250, 248))
        im.paste(Image.fromarray(r.render()), (0, 0))
        g = ImageDraw.Draw(im, "RGBA")
        for c in range(w.NX * w.NY):
            x, y = at(c % w.NX * 0.1, c // w.NX * 0.1 + 0.1)
            cell = (x, y, x + SCALE * 0.1, y + SCALE * 0.1)
            if f["now"][c] > 0.5:
                g.rectangle(cell, (60, 60, 60, 255))
            elif f["later"] is not None and f["later"][c] > 0.3:
                g.rectangle(cell, (240, 140, 30, 170))
        g.rectangle((*at(0, 2.7), *at(4.2, 0)), outline=(120, 120, 120))
        for x, y, yaw in walk.SIX + [walk.SEVENTH]:
            px, py = at(x, y)
            g.pieslice((px - 30, py - 30, px + 30, py + 30), -yaw - 22.5, -yaw + 22.5, (30, 150, 80, 70))
            g.ellipse((px - 4, py - 4, px + 4, py + 4), (30, 150, 80))
        g.line((*at(3.6, 0.7), *at(0.35, 0.7)), (40, 90, 190, 90), 2)
        for (x, y), colour in ((f["erg"], (40, 90, 190, 60)), (f["found"], None)):
            px, py = at(x, y)
            q = w.ERG_R * SCALE
            g.ellipse((px - q, py - q, px + q, py + q), colour, (200, 30, 120) if colour is None else None, 3)
        g.rectangle((0, 0, WIDE, 34), (20, 20, 20, 235))
        g.text((12, 6), "SIMULATION - no real robot, no real sensor readings", (255, 255, 255), big)
        g.text((WIDE - 110, 6), f"{f['t']:5.1f} s", (255, 255, 255), big)
        g.text((X0, 50), "Without prediction, without the rule" if plain else "Prediction on the boards + global model + rule", (20, 20, 20), big)
        g.text((X0, 78), "erg stops only for what is in its way now" if plain else "erg waits before the track of a thing at which a person stands", (70, 70, 70), small)
        walks = "walking" if f["v"] > 0.02 else "waiting" if f["t"] > P.WARM else "has not started yet"
        g.text((X0, 106), "CONTACT" if touched else f"erg: {walks}", (200, 20, 20) if touched else (40, 90, 190), big)
        if f["pushed"]:
            g.text((X0 + 300, 106), "the person pushes", (160, 60, 60), big)
        y = Y0 + 2.7 * SCALE + 16
        for colour, text in (((60, 60, 60), "occupied now, as the sensors see it"), ((240, 140, 30), "expected in 2 s")) [:1 if plain else 2]:
            g.rectangle((X0, y + 2, X0 + 14, y + 16), colour)
            g.text((X0 + 22, y), text, (40, 40, 40), small)
            y += 24
        g.ellipse((X0, y + 2, X0 + 14, y + 16), None, (200, 30, 120), 3)
        g.text((X0 + 22, y), "erg, as the sensors find it    (blue disc: where it really is)", (40, 40, 40), small)
        g.text((X0, y + 24), "green: the seven distance sensors", (40, 40, 40), small)
        if still is not None:
            return im.save(out)
        pipe.stdin.write(im.tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise SystemExit("ffmpeg failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--seed", type=int, default=130)
    p.add_argument("--n", type=int, default=60, help="episodes drawn for the seed; the episode depends on it")
    p.add_argument("--episode", type=int, default=40)
    p.add_argument("--plain", action="store_true")
    p.add_argument("--still", type=int, help="only this picture, as PNG")
    a = p.parse_args()
    torch.set_num_threads(1)
    torch.set_grad_enabled(False)
    frames, hit = record(a.seed, a.n, a.episode, a.plain)
    draw(frames, a.plain, a.out, a.still)
    print(f"{a.out}: {len(frames)} pictures, contact: {hit}, erg stood {sum(f['v'] < 0.02 and f['t'] > P.WARM for f in frames) * P.DT:.1f} s")
