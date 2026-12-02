# Phase M2.2 historical evidence recovery

The VMware checkout contains the catalogues, receipts and analyses. During M2.2, the operator recovered the originals from Windows/WSL2 and transferred the five bundles over SCP. The published destinations and offline regression results are recorded in the [M2.2 validation report](VMWARE_M22_VALIDATION.md). Use the procedure below to reproduce the recovery or verify another copy.

## Inventory

Counts are distinct manifest paths. The sets have no overlapping paths. Keep their original relative paths, including collection-time audits inside campaign directories, and retain both source copies where they exist.

| Set | Expected source | Verified destination after transfer | Required files and role |
|---|---|---|---|
| SMALL | Former `SMARTMALL_ARCHIVE` or sibling `smartmall-data-archive`, with the old checkout as fallback | `~/projects/smartmall-data-archive/` | **2,519 transfer files** comprising 1,925 raw, 189 campaign files and 405 audits. The nine processed files already in Git bring the catalogue total to **2,528**. Includes the 165 accepted runs plus historical controls, pilots, diagnostics and failures named in the catalogue. Required for archive-backed V0 tests and SMALL rebuild. |
| LARGE Phase 3 | Same historical archive. The old checkout retained originals at archival time. | Same active archive, under the original paths | **366 files** comprising 312 raw, 30 campaign files and 24 top-level audits, across six applicability and 18 pilot runs. The phase manifest covers the 342 raw and campaign files. The archive receipt covers all 366. Required for archive-wide historical re-audit and pilot comparisons. The current test suite does not directly require the full Phase 3 archive for V0. |
| LARGE Phase 4B precheck | Old WSL2 checkout's ignored `data/raw/large_v1`, `data/campaigns` and `data/audits`. Check the old archive as a fallback if manually archived later. | `~/smartmall-wsl2-reference/phase4b/` | **243 files** comprising 208 raw, 19 campaign files and 16 audits for `campaign_LARGE_phase4_precheck_20261129T003604Z_6fa2c3`. Needed for independent historical re-audit and comparison. The tracked analysis supplies the summary baseline for VMware V6. |
| Excluded attempt 1 | Same old checkout directories, with the old archive as fallback | `~/smartmall-wsl2-forensics/attempt1/` | **116 files** comprising 100 raw, nine campaign files and seven top-level audits for `campaign_LARGE_phase4_dataset_20261129T203658Z_22007c` (eight attempted runs). Forensic only. |
| Excluded attempt 2 | Same old checkout directories, with the old archive as fallback | `~/smartmall-wsl2-forensics/attempt2/` | **448 files** comprising 386 raw, 32 campaign files and 30 audits for `campaign_LARGE_phase4_dataset_20261130T181211Z_03563d` (30 attempted runs). Forensic only, including its 15 individually passing runs. |

The archive receipt records a Windows-side archive under the former user's `Projects/smartmall-data-archive`. Check that location, its `/mnt/c/Users/…/Projects/smartmall-data-archive` WSL equivalent, the old sibling directory and any custom archive path. `docs/history/` is unmanifested legacy documentation. Preserve it with the old archive if present. It is outside the counted recovery and V0.

Sources: [SMALL catalogue](../../data/catalog/SHA256SUMS), [SMALL roles](../../data/catalog/small_v1_inventory.csv), [Phase 3 manifest](../../data/validation/large_phase3/evidence_sha256.json), [archive receipt](../../data/validation/archive_receipts/receipt_20261129T003553Z.json), [precheck manifest](../../data/validation/large_phase4b/precheck_evidence_sha256.json), [attempt 1 manifest](../../data/validation/large_phase4c/attempt1_evidence_sha256.json), [attempt 2 manifest](../../data/validation/large_phase4c/attempt2_evidence_sha256.json).

## 1. Generate trusted file lists

Run this from the repository root on VMware. Run it on WSL2 as well if its checkout has all the listed manifests. If the WSL2 checkout lacks any of them, copy the five generated checksum lists to Windows/WSL2 by removable media, or copy their tracked source manifests there from a trusted checkout at `59c025e`. Keep the VMware-generated lists for destination verification.

```bash
export lists="$HOME/smartmall-m22-checksums"
mkdir -p "$lists"
python3 -B - "$lists" <<'PY'
import json
import re
import sys
from pathlib import Path, PurePosixPath

out = Path(sys.argv[1])
data = Path("data")
validation = data / "validation"

def load(name):
    return json.loads((validation / name).read_text(encoding="utf-8"))

small = {}
for line in (data / "catalog/SHA256SUMS").read_text().splitlines():
    digest, path = line.split("  ", 1)
    if not path.startswith("data/processed/"):
        small[path] = digest
receipt = load("archive_receipts/receipt_20261129T003553Z.json")
assert receipt["all_verified"]
phase3 = {entry["path"]: entry["sha256"] for entry in receipt["files"]}
for campaign in load("large_phase3/evidence_sha256.json")["campaigns"].values():
    assert all(phase3[path] == digest for path, digest in campaign["files"].items())
sets = {
    "small": (small, 2519),
    "phase3": (phase3, 366),
    "phase4b": (load("large_phase4b/precheck_evidence_sha256.json")["files"], 243),
    "attempt1": (load("large_phase4c/attempt1_evidence_sha256.json")["sha256"], 116),
    "attempt2": (load("large_phase4c/attempt2_evidence_sha256.json")["sha256"], 448),
}
seen = set()
for name, (entries, count) in sets.items():
    assert len(entries) == count and not (seen & entries.keys()), name
    seen.update(entries)
    for path, digest in entries.items():
        assert path.startswith(("data/raw/", "data/audits/", "data/campaigns/")), path
        assert ".." not in PurePosixPath(path).parts and not any(c.isspace() for c in path), path
        assert re.fullmatch(r"[0-9a-f]{64}", digest), path
    (out / f"{name}.sha256").write_text(
        "".join(f"{digest}  {path}\n" for path, digest in sorted(entries.items())),
        encoding="utf-8",
    )
    print(name, count)
PY
```

## 2. Locate and stage originals in WSL2

From Windows PowerShell, identify the old distribution with `wsl.exe --list --verbose` and open it with `wsl.exe -d <DistributionName>`. In that WSL2 shell, locate the roots before setting them.

```bash
printf 'Configured archive: %s\n' "${SMARTMALL_ARCHIVE:-unset}"
find "$HOME" /mnt/c/Users -maxdepth 5 -type d \
  \( -name smartmall-data-archive -o -name smartmall-network-digital-twin \) \
  -print 2>/dev/null
```

Set the two paths below from the result. If one root no longer exists, keep its historical path and the other root can supply matching originals. Use the lists generated in step 1. The script tries both roots and stages only paths whose bytes match the tracked digest. It reports all missing or mismatched paths and creates bundles only after verification succeeds.

```bash
set -euo pipefail
oldrepo='/actual/path/to/old/wsl2/checkout'
oldarchive='/actual/path/to/old/smartmall-data-archive'
lists="$HOME/smartmall-m22-checksums"
stage=$(mktemp -d "$HOME/smartmall-m22-source.XXXXXX")
missing=0
for name in small phase3 phase4b attempt1 attempt2; do
    mkdir "$stage/$name"
    roots=("$oldrepo" "$oldarchive")
    case "$name" in small|phase3) roots=("$oldarchive" "$oldrepo");; esac
    while IFS=' ' read -r digest path; do
        matched=false
        for root in "${roots[@]}"; do
            if [[ -f "$root/$path" ]] &&
                printf '%s  %s\n' "$digest" "$root/$path" | sha256sum --check --status; then
                install -D -m 0644 -- "$root/$path" "$stage/$name/$path"
                matched=true
                break
            fi
        done
        if ! "$matched"; then
            printf 'Missing or hash mismatch in both roots: %s %s\n' "$name" "$path" >&2
            missing=$((missing + 1))
        fi
    done < "$lists/$name.sha256"
done
if (( missing )); then
    printf '%s unresolved paths. Partial staging: %s\n' "$missing" "$stage" >&2
    exit 1
fi
for name in small phase3 phase4b attempt1 attempt2; do
    (cd "$stage/$name" && sha256sum --check --strict --quiet "$lists/$name.sha256")
done

# This location is Windows-readable. Use the Windows profile reported by PowerShell's $env:USERPROFILE.
drop='/mnt/c/Users/<WindowsUser>/Downloads/smartmall-m22'
mkdir -- "$drop"
for name in small phase3 phase4b attempt1 attempt2; do
    tar -C "$stage/$name" -czf "$drop/$name.tar.gz" data
done
(cd "$drop" && sha256sum small.tar.gz phase3.tar.gz phase4b.tar.gz \
    attempt1.tar.gz attempt2.tar.gz > bundles.sha256)
```

If only some sets are available, run the loop for those sets and retain them as staged evidence. Report each unresolved path and keep the full recovery decision pending. Never substitute regenerated measurements.

## 3. Transfer the compressed bundles

### Preferred method: SCP from Windows over VMware NAT

The guest currently reports `192.168.16.128/24` on `ens33` with DHCP and a VMware NAT gateway at `192.168.16.2`. Recheck the address before connecting. Windows can normally reach the guest directly over the VMware host NAT adapter. Prefer Windows PowerShell for the transfer because step 2 already writes the compressed bundles to the Windows Downloads directory. This avoids a dependency on WSL2 routing and leaves VMware networking unchanged. [VMware NAT networking](https://knowledge.broadcom.com/external/article?articleNumber=309842)

If the guest has the OpenSSH client only and no listener on TCP 22, install the server to receive SCP. The operator runs these privileged commands from the VMware console.

```bash
# VMware console
ip -4 -br addr show dev ens33
sudo apt-get install --no-install-recommends openssh-server
sudo systemctl start ssh.socket
ss -lnt '( sport = :22 )'
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
umask 077
mkdir -- "$HOME/smartmall-m22-incoming"
```

Run the WSL2 source staging commands in step 2, including the transport checksum command. Then run the following on the Windows host. Confirm that the fingerprint on first connection matches the one displayed at the VMware console. Authenticate with your existing guest credentials.

```powershell
$vm = '192.168.16.128'
Get-Command ssh.exe, scp.exe -ErrorAction Stop
$probe = Test-NetConnection -ComputerName $vm -Port 22 -InformationLevel Detailed
$probe
if (-not $probe.TcpTestSucceeded) { throw 'Guest TCP port 22 is unreachable' }
ssh.exe -o StrictHostKeyChecking=ask "lover@${vm}" hostname
if ($LASTEXITCODE -ne 0) { throw 'SSH verification failed' }

$drop = Join-Path $env:USERPROFILE 'Downloads\smartmall-m22'
$names = 'small.tar.gz', 'phase3.tar.gz', 'phase4b.tar.gz',
         'attempt1.tar.gz', 'attempt2.tar.gz', 'bundles.sha256'
$files = $names | ForEach-Object { Join-Path $drop $_ }
scp.exe -o StrictHostKeyChecking=yes @files "lover@${vm}:/home/lover/smartmall-m22-incoming/"
if ($LASTEXITCODE -ne 0) { throw 'SCP failed. Verify the guest incoming directory before retrying.' }
```

If Windows lacks the client and WSL2 can reach TCP 22, run this from WSL2 with the same `drop` set in step 2. Compare the SSH fingerprint on first contact.

```bash
vm=192.168.16.128
ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=ask "lover@$vm" hostname &&
    scp -o StrictHostKeyChecking=yes "$drop"/{small.tar.gz,phase3.tar.gz,phase4b.tar.gz,attempt1.tar.gz,attempt2.tar.gz,bundles.sha256} \
        "lover@$vm:/home/lover/smartmall-m22-incoming/"
```

If the connection fails with the guest listening, check the VMware host NAT adapter and guest firewall status first. On Windows use `Get-NetIPConfiguration | Where-Object InterfaceAlias -Like '*VMnet*'` and inspect the source address and interface in the TCP test output. On VMware use `sudo ufw status verbose`. Where UFW is active and is the confirmed blocker, use a temporary rule scoped to the source IPv4 printed by the Windows TCP test, with `sudo ufw allow in on ens33 from <WindowsSourceIPv4> to any port 22 proto tcp`. Remove that exact rule after transfer with `sudo ufw delete allow in on ens33 from <WindowsSourceIPv4> to any port 22 proto tcp`. If the host NAT route is unavailable or correcting it would require a VMware network change, use the ISO fallback.

After step 4 verifies the transfer, run the following from the VMware console if SSH was enabled solely for recovery.

```bash
sudo systemctl disable --now ssh.socket ssh.service
ss -lnt '( sport = :22 )'
```

### Offline fallback: ISO or USB

The guest already has working virtual optical devices and can read ISO 9660. No HGFS mount, VMware Tools, or inbound SSH listener was available. Use a VMware virtual CD/DVD attached to a Windows-hosted ISO. This keeps the transfer offline and the media read-only. Host access and an ISO creation utility are required. For example, run the following in WSL2 if `xorriso` is installed there. The operator may install that utility on the old WSL2 side or use an existing Windows ISO authoring tool if needed.

```bash
xorriso -as mkisofs -R -V SMARTMALL_M22 -o "${drop}.iso" "$drop"
```

On the VMware host, open **VM Settings → CD/DVD → Use ISO image file**, choose `Downloads\smartmall-m22.iso`, and connect the drive. Alternatively, copy the five tarballs and `bundles.sha256` to a clean USB drive and attach it via **VM → Removable Devices → [drive] → Connect** if USB passthrough is available. Confirm the media in the guest with `lsblk -o NAME,FSTYPE,LABEL,MOUNTPOINTS`. If it did not automount, run `udisksctl mount -b /dev/srN` using the actual optical device from `lsblk` or mount the USB partition the same way.

## 4. Verify and publish on VMware

Use the incoming directory for SCP or the actual mountpoint from `lsblk` for ISO or USB. These commands verify transport checksums first and every recovered file against guest-generated lists next. Extract into fresh staging as the ordinary user. Stop on any error. The final moves use no-overwrite behavior and preserve separately stored reference and forensic sets.

```bash
set -euo pipefail
repo="$HOME/projects/smartmall-network-digital-twin"
lists="$HOME/smartmall-m22-checksums"
media="$HOME/smartmall-m22-incoming"  # For ISO or USB, set this to its guest mountpoint.
stage=$(mktemp -d "$HOME/smartmall-m22-guest.XXXXXX")
set_names=(small phase3 phase4b attempt1 attempt2)
(cd "$media" && sha256sum --check --strict bundles.sha256)
for name in "${set_names[@]}"; do
    mkdir "$stage/$name"
    tar --no-same-owner --no-same-permissions -C "$stage/$name" -xzf "$media/$name.tar.gz"
    diff -u <(cut -d ' ' -f 3- "$lists/$name.sha256" | LC_ALL=C sort) \
        <(cd "$stage/$name" && find . ! -type d -printf '%P\n' | LC_ALL=C sort)
    if [[ -n "$(find "$stage/$name" ! -type d ! -type f -print -quit)" ]]; then
        printf 'Unexpected non-regular entry in %s\n' "$name" >&2
        exit 1
    fi
    (cd "$stage/$name" && sha256sum --check --strict --quiet "$lists/$name.sha256")
done

# Verify the complete SMALL catalogue, including the nine tracked processed files.
(cd "$repo" && SMARTMALL_ARCHIVE="$stage/small" \
    python3 -B scripts/catalog_small_data.py --verify)

active="$HOME/projects/smartmall-data-archive"
reference="$HOME/smartmall-wsl2-reference/phase4b"
forensic="$HOME/smartmall-wsl2-forensics"
mkdir -p "$HOME/smartmall-wsl2-reference" "$forensic"
for dest in "$active" "$reference" "$forensic/attempt1" "$forensic/attempt2"; do
    if [[ -e "$dest" || -L "$dest" ]]; then
        printf 'Destination already exists. Verify its contents before merging: %s\n' "$dest" >&2
        exit 1
    fi
done

mkdir "$stage/active"
rsync -a --ignore-existing "$stage/small/" "$stage/active/"
rsync -a --ignore-existing "$stage/phase3/" "$stage/active/"
(cd "$stage/active" && sha256sum --check --strict --quiet "$lists/small.sha256" "$lists/phase3.sha256")
mv -T --no-clobber "$stage/active" "$active"
mv -T --no-clobber "$stage/phase4b" "$reference"
mv -T --no-clobber "$stage/attempt1" "$forensic/attempt1"
mv -T --no-clobber "$stage/attempt2" "$forensic/attempt2"

(cd "$active" && sha256sum --check --strict --quiet "$lists/small.sha256" "$lists/phase3.sha256")
(cd "$reference" && sha256sum --check --strict --quiet "$lists/phase4b.sha256")
for name in attempt1 attempt2; do
    (cd "$forensic/$name" && sha256sum --check --strict --quiet "$lists/$name.sha256")
done
```

Use only the active archive for V0 and SMALL regressions. The SMALL verifier will report Phase 3 files as uncatalogued when pointed at the combined active archive. The isolated SMALL verification above avoids that ambiguity. Keep phase 4B as a comparison reference and both excluded attempts outside the active lookup and any dataset or retry inputs. Retain the old source copies and transport bundle until destination verification and regression review are complete.

## Readiness

M2.1 remains the accepted clock checkpoint. M2.2 historical recovery passed. M2.3 toolchain preparation can proceed. Full V0 still requires Mininet and zero skips, and experimental collection requires the remaining migration gates.
