#!/bin/sh
# my-toolkit dispatcher — a dumb, language-blind router.
# Resolves `my-toolkit <cmd>` to the sibling executable in this same bin/ dir.
set -eu

self_dir="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
names="@NAMES@"   # space-separated list of command names, injected at build time

list_commands() {
  echo "Available commands:"
  for n in $names; do echo "  $n"; done
}

if [ "$#" -eq 0 ] || [ "$1" = "list" ] || [ "$1" = "--help" ] || [ "$1" = "-h" ]; then
  list_commands
  [ "$#" -eq 0 ] && exit 1 || exit 0
fi

cmd="$1"; shift
target="$self_dir/$cmd"
if [ -x "$target" ]; then
  exec "$target" "$@"
fi
echo "Error: unknown command '$cmd'" >&2
echo "Run 'my-toolkit list' to see available commands." >&2
exit 1
