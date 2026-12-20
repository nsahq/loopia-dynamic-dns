# loopia-dynamic-dns

DNS update script for loopia.se. Allows automatic update of a DNS record directly from a server, pc etc., and includes a Certbot DNS-01 hook for Let's Encrypt wildcard certificates.

- [loopia-dynamic-dns](#loopia-dynamic-dns)
  - [Usage](#usage)
    - [Dynamic DNS](#dynamic-dns)
    - [Certbot DNS-01 hook](#certbot-dns-01-hook)
  - [Setup](#setup)
    - [Dependencies](#dependencies)
      - [Needed softwares](#needed-softwares)
      - [Step by step](#step-by-step)
  - [CONFIGURATION](#configuration)
    - [Loopia API privileges](#loopia-api-privileges)
    - [Logging](#logging)
      - [Log levels](#log-levels)
    - [Configuration](#configuration-1)

## Usage

### Dynamic DNS

```bash
python3 update.py
```

### Certbot DNS-01 hook

`certbot_dns_hook.py` reuses the same `config.yml` and logging setup to answer Let's Encrypt DNS-01 challenges (including wildcard certificates). Certbot sets `CERTBOT_DOMAIN` and `CERTBOT_VALIDATION` automatically when invoking the hooks.

```bash
sudo certbot certonly \
  --manual \
  --preferred-challenges dns \
  --manual-auth-hook "/path/to/venv/bin/python3 /path/to/loopia-dynamic-dns/certbot_dns_hook.py auth" \
  --manual-cleanup-hook "/path/to/venv/bin/python3 /path/to/loopia-dynamic-dns/certbot_dns_hook.py cleanup" \
  -d example.com -d "*.example.com"
```

Optional CLI flags:

- `--config PATH` — path to `config.yml` (default: `config.yml` alongside the script)
- `--zone ZONE` — explicit Loopia DNS zone (auto-detected via `getDomains` if omitted)
- `--wait SECONDS` — seconds to wait for DNS propagation after creating the TXT record (default: `60`)

## Setup

For anyone with some python experience this should be straight forward.

### Dependencies

- requests
- pyyaml

#### Needed softwares

- python3.x (`certbot_dns_hook.py` requires Python 3.10+)

#### Step by step

1. Clone the repo or get the script files to your hard drive in some other way
2. Install pre-requisite packages locally or in your virtual environment

```bash
pip install -r requirements.txt
```

3. Make a copy of `sample-config.yml` and name it `config.yml`

```bash
cp sample-config.yml config.yml
```

4. Configure `config.yml` with your settings (see configuration section)
5. Run script `update.py`

```bash
python3 update.py
```

## CONFIGURATION

The script in its current form uses a yaml file for housing configuration.
A sample config has been provided and can be used as a base for your settings.

To update the base domain, simply put `'@'` as the subdomain, just as you would in any bind9 zone file.

### Loopia API privileges

You have to create an API user in Loopia's "Kundzon" with the following privileges:

For `update.py`:

- `getZoneRecords`
- `addZoneRecord`
- `updateZoneRecord`
- `removeZoneRecord` *(only needed if duplicate A records exist)*

Additionally required for `certbot_dns_hook.py`:

- `removeZoneRecord`
- `getSubdomains`
- `addSubdomain`
- `getDomains` *(optional if you pass `--zone` explicitly)*

### Logging

Logging is supported in the application.
As of now both file logging and stream logging (console) is added and can be enabled by configuration.

```yaml
log_level_console: 10
log_level_file: 0
log_file: application.log
```

#### Log levels

| Log level | Value |
| --------- | ----- |
| Disabled  | 0     |
| DEBUG     | 10    |
| INFO      | 20    |
| WARNING   | 30    |
| ERROR     | 40    |
| CRITICAL  | 50    |

Setting a value to one of these numbers means you will see that level and all levels of a higher number in the console output. Example that will show Information, Warning, Error and Critical log messages:

```yaml
log_level_console: 20
```

### Configuration

The script will be looking for the file `config.yml` for its settings.

Copy or rename `sample-config.yml` to `config.yml` and update with your own settings.
