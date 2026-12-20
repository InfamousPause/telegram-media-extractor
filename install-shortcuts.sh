#!/usr/bin/env bash
# macOS / Linux: makes the teldown and teldownweb commands available in any terminal.
set -e
root="$(cd "$(dirname "$0")" && pwd)"
target="$HOME/.local/bin"
mkdir -p "$target"
chmod +x "$root/bin/teldown" "$root/bin/teldownweb" "$root/scripts/prepare.sh"
ln -sf "$root/bin/teldown" "$target/teldown"
ln -sf "$root/bin/teldownweb" "$target/teldownweb"
(cd "$root" && . scripts/prepare.sh)
echo
echo "Installed: $target/teldown and $target/teldownweb"
case ":$PATH:" in
  *":$target:"*) ;;
  *) echo "Add this line to ~/.zshrc or ~/.bashrc, then open a new terminal:"
     echo "  export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac
echo "Then type: teldown (terminal) or teldownweb (browser app)."
