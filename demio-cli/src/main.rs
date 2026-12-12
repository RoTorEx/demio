mod demo;
mod input;
mod mcp;
mod overlay;
mod protocol;
mod registry;
mod run;
mod selector;
mod usage;
use anyhow::{Context, Result, bail};
use registry::{Channel, Config, THEMES, config_path};
use std::{
    fs,
    io::{self, IsTerminal},
    path::Path,
    process::Command,
    sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
    },
};
const HELP: &str = "Demio — one remote for project demos\n\nUsage: demio [OPTIONS] [COMMAND]\n\n  mcp                           Serve read-only scenario tools over stdio\n  list [--json]                 List demos/scenarios and creation times\n  register FILE [--replace]      Register a demo or scenario manifest\n  unregister ID                 Remove registry entry, preserve project files\n  validate FILE                 Validate demo/scenario without executing code\n  doctor ID                     Ask adapter for a read-only readiness check\n  run ID [--no-overlay] [--auto|--dry-run]  Run by exact scenario ID\n                                --dry-run: narration only, nothing executed\n  init DIRECTORY                Scaffold a demo, scenarios and instructions\n  setup-config                  Create missing configuration\n  config                        Print configuration and path\n  themes                        List themes\n  theme NAME                    Set terminal theme\n  update                        Install latest verified release\n  help / --help                 Show this help\n  version / -V / --version      Show version\n  -v / --verbose                Show diagnostic details on stderr\n\nWithout a command: select a scenario interactively (list outside a terminal);\nEnter opens the presenter and d opens a rehearsal.\ns  Start scenario    F9  Next    F7  Previous view\nc  Confirm completion    q / Ctrl+C  Stop\n";
fn main() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let mut first = 0;
    for arg in &mut args {
        if arg == "--verbose" {
            first += 1;
        } else if let Some(flags) = arg.strip_prefix('-')
            && !flags.is_empty()
            && flags.bytes().all(|flag| matches!(flag, b'v' | b'V'))
        {
            if flags.contains('V') {
                *arg = "-V".to_string();
                break;
            }
            first += 1;
        } else {
            break;
        }
    }
    let verbose = first > 0;
    let args = &args[first..];
    let command = args.first().map(String::as_str).unwrap_or("");
    let first_operand = args.get(1).map(String::as_str);
    let result = match (command, first_operand) {
        ("-h", _) | (_, Some("-h")) => {
            Err(anyhow::anyhow!("unknown option: -h. Run demio --help."))
        }
        ("help" | "--help", _) => {
            print!("{HELP}");
            Ok(())
        }
        ("version" | "--version" | "-V", _) => {
            println!("demio {}", env!("CARGO_PKG_VERSION"));
            Ok(())
        }
        (command, Some("--help")) => {
            if let Some(help) = command_help(command) {
                println!("Usage: demio {help}");
                Ok(())
            } else {
                Err(anyhow::anyhow!(
                    "Unknown command: {command}. Run demio --help."
                ))
            }
        }
        ("mcp", None) => mcp::serve(io::stdin().lock(), io::stdout().lock()),
        ("mcp", _) => Err(anyhow::anyhow!("Usage: demio mcp")),
        ("--overlay-settings", _) => overlay::command(&args[1..]),
        _ => {
            if let Ok(home) = registry::product_home() {
                if verbose {
                    stderr_message(&format!("Demio home: {}", home.display()));
                }
                usage::init("demio", home.join("logs/demio.jsonl"));
            }
            let op = usage::Operation::start("command");
            let result = application(args, command);
            op.finish(
                if result.is_ok() { "success" } else { "error" },
                serde_json::json!({}),
            );
            result
        }
    };
    if let Err(error) = result {
        stderr_message(&format!("Error: {error:#}"));
        std::process::exit(1);
    }
}

fn command_help(command: &str) -> Option<&'static str> {
    HELP.lines()
        .filter_map(|line| line.strip_prefix("  "))
        .find(|line| line.split_whitespace().next() == Some(command))
}

pub(crate) fn stderr_message(message: &str) {
    if io::stderr().is_terminal() {
        let text = message.replace("\r\n", "\n").replace('\n', "\r\n");
        eprint!("\r{text}\r\n");
    } else {
        eprintln!("{message}");
    }
}
fn argument<'a>(args: &'a [String], index: usize, usage: &str) -> Result<&'a str> {
    args.get(index)
        .map(String::as_str)
        .with_context(|| format!("Usage: {usage}"))
}
fn application(args: &[String], command: &str) -> Result<()> {
    usage::event(
        "command_selected",
        "started",
        serde_json::json!({"mode":match command {
            ""=>"default",
            "list"|"register"|"unregister"|"validate"|"doctor"|"run"|"init"|"setup-config"|"config"|"themes"|"theme"|"update"=>command,
            _=>"unknown"
        }}),
    );
    let cancelled = Arc::new(AtomicBool::new(false));
    let signal = cancelled.clone();
    ctrlc::set_handler(move || signal.store(true, Ordering::Relaxed))?;
    let mut config = Config::load()?;
    match command {
        "" => {
            if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
                return list(&config, false);
            }
            if let Some((channel, path, dry)) = selector::choose(&config, &cancelled)? {
                run::run(channel, path, &config.theme, false, false, dry, cancelled)?;
            }
        }
        "list" => {
            if args.len() > 2 || (args.len() == 2 && args[1] != "--json") {
                bail!("Usage: demio list [--json]");
            }
            list(&config, args.get(1).is_some())?;
        }
        "register" => {
            if args.len() > 3 || (args.len() == 3 && args[2] != "--replace") {
                bail!("Usage: demio register FILE [--replace]");
            }
            let path = Path::new(argument(args, 1, "demio register FILE [--replace]")?);
            let ids = if demo::is_demo(path)? {
                config.register_demo(path, args.get(2).is_some())?
            } else {
                vec![config.register(path, args.get(2).is_some())?]
            };
            for id in ids {
                println!("Registered {id}. Run: demio run {id}");
            }
        }
        "unregister" => {
            let id = argument(args, 1, "demio unregister ID")?;
            if config.channels.remove(id).is_none() {
                bail!("Unknown channel ID: {id}");
            }
            config.save()?;
            println!("Unregistered {id}; project files preserved");
        }
        "validate" => {
            let path = Path::new(argument(args, 1, "demio validate FILE")?).canonicalize()?;
            let paths = if demo::is_demo(&path)? {
                demo::Demo::load(&path)?.scenario_paths(&path)?
            } else {
                vec![path]
            };
            for path in paths {
                let channel = Channel::load(&path)?;
                channel.workspace_path(&path)?;
                println!(
                    "Valid scenario: {} [{}] — {} steps",
                    channel.name,
                    channel.id,
                    channel.steps.len()
                );
            }
        }
        "doctor" => {
            let (channel, path) = config.resolve(argument(args, 1, "demio doctor ID")?)?;
            run::doctor(&channel, &path, &cancelled)?;
        }
        "run" => {
            let id = argument(args, 1, "demio run ID [--no-overlay] [--auto|--dry-run]")?;
            for option in args.iter().skip(2) {
                if !matches!(option.as_str(), "--auto" | "--no-overlay" | "--dry-run") {
                    bail!("Unknown run option: {option}");
                }
            }
            let auto = args.iter().any(|x| x == "--auto");
            let dry = args.iter().any(|x| x == "--dry-run");
            if auto && dry {
                bail!("--auto executes every step and --dry-run executes none; choose one");
            }
            let (channel, path) = config.resolve(id)?;
            run::run(
                channel,
                path,
                &config.theme,
                auto,
                args.iter().any(|x| x == "--no-overlay"),
                dry,
                cancelled,
            )?;
        }
        "setup-config" => {
            if !config_path()?.exists() {
                config.save()?;
            }
            println!("{}", config_path()?.display());
        }
        "config" => {
            println!(
                "Config: {}\n{}",
                config_path()?.display(),
                toml::to_string_pretty(&config)?
            );
        }
        "themes" => {
            for theme in THEMES {
                println!("{theme}{}", if config.theme == theme { " *" } else { "" });
            }
        }
        "theme" => {
            let theme = argument(args, 1, "demio theme NAME")?;
            if !THEMES.contains(&theme) {
                bail!("Unknown theme; run demio themes");
            }
            config.theme = theme.into();
            config.save()?;
            println!("Theme: {theme}");
        }
        "init" => scaffold(Path::new(argument(args, 1, "demio init DIRECTORY")?))?,
        "update" => {
            let executable = std::env::current_exe()?.canonicalize()?;
            let script = executable
                .parent()
                .context("Executable parent unavailable")?
                .join("demio-install.sh");
            if !script.is_file() {
                bail!("Installer missing; reinstall from the release installer");
            }
            let legacy_root = registry::home()?.join(".x-cli-demio");
            let legacy = registry::installation_root(&executable) == Some(legacy_root.as_path());
            let mut installer = Command::new("sh");
            installer
                .arg(script)
                .arg("--install-dir")
                .arg(registry::product_home()?);
            if !legacy {
                installer.arg("--no-path-update");
            }
            let status = installer.status()?;
            if !status.success() {
                bail!("Update failed; previous executable was preserved until verification");
            }
        }
        _ => bail!("Unknown command: {command}. Run demio --help."),
    }
    Ok(())
}
fn list(config: &Config, json: bool) -> Result<()> {
    let entries = config.listing();
    if json {
        println!("{}", serde_json::to_string_pretty(&entries)?);
    } else if entries.is_empty() {
        println!(
            "No channels registered.\nCreate one: demio init ./my-demo\nRegister it: demio register ./my-demo/channel.json"
        );
    } else {
        println!("{:<24} DEMO / SCENARIO", "ID");
        for entry in entries {
            println!(
                "{:<24} {}{}",
                entry.id,
                entry
                    .demo
                    .as_ref()
                    .map(|demo| format!("{} | {}", demo.name, entry.name))
                    .unwrap_or_else(|| entry.display_name.clone()),
                if entry.available {
                    ""
                } else {
                    " [unavailable]"
                }
            );
            println!(
                "                         Created: {} Warsaw",
                entry.created_label()
            );
            println!(
                "                         {}\n",
                if entry.description.trim().is_empty() {
                    "No description provided"
                } else {
                    &entry.description
                }
            );
        }
    }
    Ok(())
}
fn scaffold(path: &Path) -> Result<()> {
    if path.exists() && fs::read_dir(path)?.next().is_some() {
        bail!(
            "Refusing to overwrite nonempty demo folder {}",
            path.display()
        );
    }
    fn id() -> Result<String> {
        use std::io::Read;
        let mut bytes = [0u8; 6];
        fs::File::open("/dev/urandom")?.read_exact(&mut bytes)?;
        let alphabet = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
        Ok(bytes
            .iter()
            .map(|byte| alphabet[*byte as usize % alphabet.len()] as char)
            .collect())
    }
    let templates = [
        (
            "navigation",
            include_str!("../../examples/browser/scenarios/navigation.json"),
        ),
        (
            "waiting",
            include_str!("../../examples/browser/scenarios/waiting.json"),
        ),
        (
            "katherine-johnson",
            include_str!("../../examples/browser/scenarios/katherine-johnson.json"),
        ),
        (
            "grace-hopper",
            include_str!("../../examples/browser/scenarios/grace-hopper.json"),
        ),
        (
            "alan-turing",
            include_str!("../../examples/browser/channel.json"),
        ),
        (
            "apollo-provenance",
            include_str!("../../examples/browser/scenarios/apollo-provenance.json"),
        ),
        (
            "usgs-tohoku",
            include_str!("../../examples/browser/scenarios/usgs-tohoku.json"),
        ),
        ("mac-file", include_str!("../../examples/mac/scenario.json")),
        (
            "terminal-menu",
            include_str!("../../examples/mac/terminal-scenario.json"),
        ),
    ];
    fs::create_dir_all(path.join("shared"))?;
    let mut ids = std::collections::HashSet::new();
    let mut scenarios = Vec::new();
    let demo_id = id()?;
    ids.insert(demo_id.clone());
    for (variant, template) in templates {
        let mut identity = id()?;
        while !ids.insert(identity.clone()) {
            identity = id()?;
        }
        let mut scenario: serde_json::Value = serde_json::from_str(template)?;
        if variant == "alan-turing" {
            // The standalone example declares defaults that the scaffold inherits.
            let fields = scenario
                .as_object_mut()
                .context("Expected a scenario object")?;
            for field in ["workspace", "adapter", "project"] {
                fields.remove(field);
            }
        }
        scenario["id"] = identity.into();
        scenario["demo"] = "../../demo.json".into();
        scenario["created_at"] = serde_json::to_value(registry::now())?;
        let folder = format!("scenarios/{variant}");
        fs::create_dir_all(path.join(&folder))?;
        let relative = format!("{folder}/scenario.json");
        fs::write(
            path.join(&relative),
            format!("{}\n", serde_json::to_string_pretty(&scenario)?),
        )?;
        scenarios.push(relative);
    }
    let demo = serde_json::json!({
        "schema_version":1,
        "id":demo_id,
        "name":"Demio rehearsals",
        "project":"Demio",
        "description":"Rehearse short and extended Chrome routes, presenter controls, Terminal navigation and a Mac file walkthrough.",
        "workspace":".",
        "adapter":[".venv/bin/python","-B","-u","shared/web.py"],
        "input":{"typing_speed":1.0,"pointer_speed":1.0,"scroll_speed":1.0},
        "scenarios":scenarios
    });
    fs::write(
        path.join("demo.json"),
        format!("{}\n", serde_json::to_string_pretty(&demo)?),
    )?;
    for (name, content) in [
        ("AGENTS.md", include_str!("../../templates/demo/AGENTS.md")),
        ("README.md", include_str!("../../templates/demo/README.md")),
        (
            "AUTHORING.md",
            include_str!("../../templates/demo/AUTHORING.md"),
        ),
        (
            "requirements.txt",
            include_str!("../../examples/browser/requirements.txt"),
        ),
        (
            "shared/web.py",
            include_str!("../../examples/browser/web.py"),
        ),
        (
            "shared/browser_input.py",
            include_str!("../../examples/browser/browser_input.py"),
        ),
        (
            "shared/apollo.py",
            include_str!("../../examples/browser/apollo.py"),
        ),
        (
            "shared/apollo_route.py",
            include_str!("../../examples/browser/apollo_route.py"),
        ),
        (
            "shared/usgs.py",
            include_str!("../../examples/browser/usgs.py"),
        ),
        (
            "shared/mac_file.py",
            include_str!("../../examples/mac/mac_file.py"),
        ),
        (
            "shared/terminal_input.py",
            include_str!("../../examples/mac/terminal_input.py"),
        ),
        (
            "shared/terminal_demo.py",
            include_str!("../../examples/mac/terminal_demo.py"),
        ),
        (
            "shared/terminal_menu.py",
            include_str!("../../examples/mac/terminal_menu.py"),
        ),
    ] {
        fs::write(path.join(name), content)?;
    }
    println!(
        "Created demo {} with browser and Mac rehearsals. See README.md for setup. Register with demio register {}/demo.json",
        path.display(),
        path.display()
    );
    Ok(())
}
