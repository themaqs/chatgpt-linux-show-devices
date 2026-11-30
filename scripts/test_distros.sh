#!/usr/bin/env bash
# Run portable tests in disposable containers; never mount host devices or credentials.
set -uo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P) || exit 1
command -v docker >/dev/null || { echo 'Docker is required.' >&2; exit 1; }
docker info >/dev/null 2>&1 || {
    echo 'Docker is unavailable. Start the daemon and check your access.' >&2
    exit 1
}

if [ "$#" -eq 0 ] || { [ "$#" -eq 1 ] && [ "$1" = all ]; }; then
    set -- debian fedora arch
fi
for distro in "$@"; do
    case "$distro" in
        debian|fedora|arch) ;;
        *) echo 'Usage: bash scripts/test_distros.sh [all | debian fedora arch]' >&2; exit 2 ;;
    esac
done

log_dir=$(mktemp -d /tmp/chatgpt-distro-tests.XXXXXX) || exit 1
echo "Logs: $log_dir"
failed=0
for distro in "$@"; do
    case "$distro" in
        debian)
            image=debian:13-slim
            setup='apt-get update -qq && apt-get install -y --no-install-recommends python3 acl nodejs'
            ;;
        fedora)
            image=fedora:44
            setup='dnf install -y python3 acl nodejs'
            ;;
        arch)
            image=archlinux:base
            setup='pacman -Syu --noconfirm --needed python acl nodejs'
            ;;
    esac
    echo "Testing $distro ($image)..."
    if docker run --rm --cpus=2 --memory=1g --pids-limit=256 \
        --mount "type=bind,src=$project_dir,dst=/work,readonly" \
        --workdir /work --env PYTHONDONTWRITEBYTECODE=1 \
        "$image" sh -ec "$setup && cat /etc/os-release && python3 --version && python3 -m unittest discover -s tests -v" \
        >"$log_dir/$distro.log" 2>&1; then
        echo "$distro: PASS"
        tail -n 5 "$log_dir/$distro.log"
    else
        echo "$distro: FAIL (see $log_dir/$distro.log)"
        tail -n 20 "$log_dir/$distro.log"
        failed=1
    fi
    docker image inspect --format '{{json .RepoDigests}}' "$image" \
        >"$log_dir/$distro-image.json" 2>/dev/null || true
done
echo "Full reports: $log_dir"
echo 'Container tests do not validate the desktop UI, real TPM hardware, or systemd/udev events.'
exit "$failed"
