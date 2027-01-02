//! Trains and splits a model with dyne from recorded pairs, as dyne's example `convert_recorded`, with the width of the small
//! models as an option.
//!
//! ```text
//! oersted-convert WIDTH OUT [the options of `dyne partition --ai-mode structure-native` and --devices]
//! ```
//!
//! Written by an AI assistant (Claude Code), 2027-01-01.

use dyne_split::device_map::DeviceMapInput;
use dyne_split::error::{SplitError, SplitResult};
use dyne_split::num::Format;
use dyne_split::sn::command;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if let Err(e) = run(&args) {
        eprintln!("{}", e.to_json());
        std::process::exit(1);
    }
}

fn run(args: &[String]) -> SplitResult<()> {
    let bad = |what: &str, why: &str| SplitError::bad_input(what, why);
    let (Some(width), Some(out)) = (args.first().and_then(|w| w.parse::<usize>().ok()), args.get(1)) else {
        return Err(bad("arguments", "WIDTH OUT [options]"));
    };
    let options = args[2..].chunks(2).map(|c| (c.len() == 2).then(|| (c[0].clone(), c[1].clone())).ok_or_else(|| bad(&c[0], "a value is missing"))).collect::<SplitResult<Vec<_>>>()?;
    if let Some((k, _)) = options.iter().find(|(k, _)| k != "--devices" && !command::OPTIONS.contains(&k.as_str())) {
        return Err(bad(k, "not an option"));
    }
    let option = |name: &str| options.iter().find(|(k, _)| k == name).map(|(_, v)| v.clone());
    let devices = DeviceMapInput::from_arg(option("--devices").as_deref())?;
    let mut arguments = command::arguments(&option, &|_| false)?;
    arguments.settings.hidden = width;
    let c = command::partition_recorded(Format::F32, &devices, &arguments, &Default::default())?;
    command::write_files(std::path::Path::new(out), &devices, &c, &[])?;
    println!("kind {}, {} = {}, {} training steps", c.kind.name(), c.equivalence.metric, c.equivalence.value, c.equivalence.steps);
    Ok(())
}
