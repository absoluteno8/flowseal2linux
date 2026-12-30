#!/usr/bin/env python3
"""Port a Flowseal/zapret-discord-youtube (.bat) strategy to a zapret2 config for Linux."""
import argparse, hashlib, re, shutil, sys, time
from pathlib import Path

# Loaded automatically by the zapret2 init scripts
STD_LUA = {"zapret-lib.lua", "zapret-antidpi.lua", "zapret-auto.lua"}
OFF = "GF_OFF"
# Same as load_user_lists in service.bat: zapret treats an empty list as no filter at all
USER_LISTS = {
    "list-general-user.txt": "domain.example.abc\n",
    "list-exclude-user.txt": "domain.example.abc\n",
    "ipset-exclude-user.txt": "203.0.113.113/32\n",
}


def load_service(repo):
    """Read YouTube WS modes and the Game Filter port ranges from service.bat."""
    text = (repo / "service.bat").read_text(encoding="utf-8", errors="replace")

    def find(pattern):
        match = re.search(pattern, text, re.M)
        if not match:
            sys.exit(f"service.bat format has changed, nothing matches: {pattern}")
        return match.group(1)

    def setting(name):
        return find(rf'^[^\n]*?set "{name}=(.+)"[ \t]*$')

    # call :youtube_ws_mode <name> ["<desync actions>" ["<global option>"]]
    modes = {name: (actions, extra) for name, actions, extra in re.findall(
        r'^call :youtube_ws_mode ([\w-]+)(?: +"([^"\n]*)")?(?: +"([^"\n]*)")?', text, re.M)}
    if not modes:
        sys.exit("No YouTube WS modes found in service.bat")
    return {
        "modes": modes,
        "default": find(r'if not exist "%YoutubeWSFile%" set "YoutubeWSRequestedMode=([\w-]+)"'),
        # the first YoutubeWS* assignments are empty resets, ".+" skips them
        "options": setting("YoutubeWSOptions").replace("..\\lua\\", "%LUA%"),
        "profile": setting("YoutubeWSProfile"),
        "tcp_range": find(r'^set "GameFilterTCPRange=([\d,-]+)"'),
        "udp_range": find(r'^set "GameFilterUDPRange=([\d,-]+)"'),
    }


def read_command(bat):
    """Join the winws2.exe command line, following '^' continuations."""
    lines = bat.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next((i for i, s in enumerate(lines) if "winws2.exe" in s), None)
    if start is None:
        sys.exit(f"{bat.name}: no winws2.exe launch found (old zapret1 format?)")
    cmd = ""
    for line in lines[start:]:
        line = line.rstrip()
        if not line:
            continue  # blank lines between continuations do not end the command
        if not line.endswith("^"):
            cmd += line
            break
        cmd += line[:-1] + " "
    return re.sub(r"\^(.)", r"\1", cmd.split('winws2.exe"', 1)[1])


def convert(bat, dest, game, ytws, service):
    cmd = read_command(bat)
    actions, extra = service["modes"][ytws]
    options = profile = ""
    if actions:  # the "disabled" mode has no actions
        options = f'{service["options"]} {extra}'
        profile = service["profile"].replace("%YoutubeWSActions%", actions)
    variables = {
        "%YoutubeWSOptions%": options,
        "%YoutubeWSProfile%": profile,
        "%GameFilterTCP%": service["tcp_range"] if game in ("tcp", "all") else OFF,
        "%GameFilterUDP%": service["udp_range"] if game in ("udp", "all") else OFF,
    }
    for key, value in variables.items():
        cmd = cmd.replace(key, value)
    for key, folder in (("%BIN%", "bin"), ("%LISTS%", "lists"), ("%LUA%", "lua")):
        cmd = cmd.replace(key, f"{dest}/{folder}/")

    ports, profiles, current, extra_lua = {}, [], [], []
    for token in re.findall(r'(?:"[^"]*"|[^\s"])+', cmd):
        token = token.replace('"', "")
        key, _, value = token.partition("=")
        if key in ("--wf-tcp-out", "--wf-udp-out"):
            proto = key[5:8].upper()
            ports[proto] = ",".join(p for p in value.split(",") if p != OFF)
            continue
        if key.startswith("--wf-"):
            continue  # WinDivert filters, not needed on Linux
        if key == "--lua-init":
            if Path(value.lstrip("@")).name in STD_LUA:
                continue
            if not value.startswith("@"):  # move inline Lua code into a file
                name = f"inline-{hashlib.sha256(value.encode()).hexdigest()[:8]}.lua"
                extra_lua.append((name, value))
                token = f"--lua-init=@{dest}/lua/{name}"
        if re.search(r"%\w+%", token):
            sys.exit(f"{bat.name}: unknown variable in '{token}', the script needs an update")
        if token == "--new":
            profiles.append(current)
            current = []
        else:
            if key == "--name":
                token = token.replace(" ", "_")
            current.append(token)
    profiles.append(current)
    # Game Filter is off: drop those profiles entirely
    profiles = [p for p in profiles if p and not any(OFF in t for t in p)]
    # blank line between sections; separate global options from the first profile
    opt = " --new\n\n".join("\n".join(p) for p in profiles)
    opt = opt.replace("\n--template=", "\n\n--template=", 1)
    if re.search(r'["$`]', opt):
        sys.exit("The options contain characters that are unsafe in a shell config")
    return opt, ports, extra_lua


def install_files(repo, dest, extra_lua):
    for folder, pattern in (("bin", "*.bin"), ("lua", "*.lua"), ("lists", "*.txt")):
        (dest / folder).mkdir(parents=True, exist_ok=True)
        for src in (repo / folder).glob(pattern):
            if src.name in STD_LUA:
                continue
            if src.name.endswith("-user.txt") and (dest / folder / src.name).exists():
                continue  # keep your own lists
            shutil.copyfile(src, dest / folder / src.name)
    for name, text in USER_LISTS.items():
        path = dest / "lists" / name
        if not path.exists():
            path.write_text(text)
    for name, code in extra_lua:
        (dest / "lua" / name).write_text(code + "\n")
    blobs = dest / "lua" / "blobs.lua"
    if blobs.exists():
        text = blobs.read_text(encoding="utf-8")
        text, n = re.subn(r"local folders = \{[^}]*\}",
                          lambda _: f'local folders = {{ "{dest}/bin/" }}', text)
        if not n:
            sys.exit("The blobs.lua format has changed, the script needs an update")
        blobs.write_text(text, encoding="utf-8")


def set_var(config, name, value):
    line = f'{name}="{value}"' if "\n" in value else f"{name}={value}"
    pattern = rf'^{name}=(?:"[^"]*"|.*)$'
    config, n = re.subn(pattern, lambda _: line, config, count=1, flags=re.M)
    return config if n else f"{config.rstrip()}\n{line}\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo", type=Path, help="path to the Flowseal repository")
    ap.add_argument("strategy", nargs="?", help='e.g. general, ALT3, "FAKE TLS AUTO"')
    ap.add_argument("--zapret", type=Path, default=Path("/opt/zapret2"))
    ap.add_argument("--game", choices=["off", "tcp", "udp", "all"], default="off")
    ap.add_argument("--ytws", help="YouTube WS mode from service.bat, or disabled")
    ap.add_argument("--dry-run", action="store_true", help="only print the result")
    args = ap.parse_args()

    bats = {re.sub(r"^general \((.*)\)$", r"\1", p.stem): p
            for p in sorted(args.repo.glob("general*.bat"))}
    if not bats:
        sys.exit("No general*.bat files in the given folder")
    if not args.strategy:
        print("\n".join(bats))
        return
    bat = bats.get(args.strategy)
    if not bat:
        sys.exit(f"No such strategy. Available: {', '.join(bats)}")

    dest = (args.zapret / "flowseal").resolve()
    if " " in str(dest):
        sys.exit("The zapret path must not contain spaces")
    service = load_service(args.repo)
    ytws = args.ytws or service["default"]
    if ytws not in service["modes"]:
        sys.exit(f"No such YouTube WS mode. Available: {', '.join(service['modes'])}")
    opt, ports, extra_lua = convert(bat, dest, args.game, ytws, service)

    target = args.zapret / "config"
    source = target if target.exists() else args.zapret / "config.default"
    if source.exists():
        config = source.read_text(encoding="utf-8")
    elif args.dry_run:
        config = ""
    else:
        sys.exit(f"{source} not found: install zapret2 first")
    config = set_var(config, "NFQWS2_ENABLE", "1")
    config = set_var(config, "NFQWS2_PORTS_TCP", ports["TCP"])
    config = set_var(config, "NFQWS2_PORTS_UDP", ports["UDP"])
    config = set_var(config, "NFQWS2_OPT", f"\n{opt}\n")

    if args.dry_run:
        print(f'NFQWS2_PORTS_TCP={ports["TCP"]}\nNFQWS2_PORTS_UDP={ports["UDP"]}\n'
              f'NFQWS2_OPT="\n{opt}\n"')
        return
    install_files(args.repo, dest, extra_lua)
    if target.exists():
        backup = target.with_name(f"config.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(target, backup)
        print(f"Backup: {backup}")
    target.write_text(config, encoding="utf-8")
    print(f"Strategy '{args.strategy}' written to {target}")
    print("Now run: sudo systemctl restart zapret2")


if __name__ == "__main__":
    main()
