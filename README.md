# flowseal2linux

Strategies from [Flowseal/zapret-discord-youtube](https://github.com/Flowseal/zapret-discord-youtube),
ported to [zapret2](https://github.com/bol-van/zapret2) on Linux. Checked for updates daily.

- `configs/` – one ready config per strategy (Game Filter off, default YouTube WS mode)
- `flowseal/` – lists, fake packets and Lua files the configs use

Every strategy must be accepted by `nfqws2` before it is published.
This does **not** mean it works with your provider.

## Usage

zapret2 must be installed in `/opt/zapret2`.

```bash
./install.sh                 # list strategies
sudo ./install.sh general    # install one, run again to switch
```

Other options (Game Filter, YouTube WS mode): run the converter yourself,
see `python3 flowseal2linux.py -h`. Automatic updates on your machine: see `vm/`.

## Credits

Strategies and lists: Flowseal (MIT, see `flowseal/LICENSE.txt`). zapret2: bol-van.
This is an unofficial port.
