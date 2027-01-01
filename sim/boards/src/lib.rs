//! Six boards per episode, each with its area of the room, that exchange cells and shifts once per step; what a neighbour sends is used one step
//! later. Called from `sim/boards.py`. Written by an AI assistant (Claude Code), 2027-01-01.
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

type Sent = Option<(Vec<u8>, Vec<u8>)>;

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
pub extern "C" fn boards_new(episodes: usize, step_ms: i32, back: usize, oldest: u32, oldest_shift: u32, limit: u32, whole: bool) -> *mut Rooms {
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
    Box::into_raw(Box::new(Rooms { rooms: (0..episodes).map(|_| room()).collect(), step: 0, limit, whole, back: back as u32, count: [0; 4] }))
}

/// # Safety
/// `cells` has episodes x 1134 bytes, `out` episodes x 4 x 1134.
#[no_mangle]
pub unsafe extern "C" fn boards_step(all: *mut Rooms, cells: *const u8, out: *mut u8) {
    let all = &mut *all;
    let n = all.rooms.len();
    let (cells, out) = (std::slice::from_raw_parts(cells, n * CELLS), std::slice::from_raw_parts_mut(out, n * 4 * CELLS));
    let step = all.step;
    for (e, room) in all.rooms.iter_mut().enumerate() {
        let mut fresh: Vec<Vec<Sent>> = room.near.iter().map(|x| x.iter().map(|_| None).collect()).collect();
        for a in 0..room.boards.len() {
            let b = &mut room.boards[a];
            assert!(b.begin(step, &cut(area(a, all.whole), &cells[e * CELLS..(e + 1) * CELLS])));
            for (l, s) in room.sent[a].iter().enumerate() {
                if let Some((c, h)) = s {
                    assert!(b.take_cells(l, step - 1, c) && b.take_shifts(l, step - 1, h), "a message does not fit");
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
            for (l, &to) in room.near[a].iter().enumerate() {
                let mut buffer = vec![0u8; CELLS];
                let k = b.cells_for(l, &mut buffer);
                let c = buffer[..k].to_vec();
                let k = b.shifts_for(l, &mut buffer);
                let back = room.near[to].iter().position(|&x| x == a).unwrap();
                fresh[to][back] = Some((c, buffer[..k].to_vec()));
            }
            let own = area(a, all.whole);
            let mut ahead = vec![0u8; b.own_cells()];
            for (h, &ms) in AHEAD_MS.iter().enumerate() {
                b.predict(ms, &mut ahead);
                for (r, row) in ahead.chunks_exact(own.w * 3).enumerate() {
                    let at = (e * 4 + h) * CELLS + (own.y * 3 + r) * NX * 3 + own.x * 3;
                    out[at..at + row.len()].copy_from_slice(row);
                }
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
