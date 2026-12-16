#!/bin/sh
set -eu
exec "$(dirname "$0")/credentials.sh" uninstall "$@"
