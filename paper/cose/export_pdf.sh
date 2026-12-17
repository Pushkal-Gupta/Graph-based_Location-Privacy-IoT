#!/bin/bash
# Export Word files to PDF through Microsoft Word. Usage: ./export_pdf.sh file.docx ...
for f in "$@"; do
  f="$(cd "$(dirname "$f")" && pwd)/$(basename "$f")"; out="${f%.docx}.pdf"; rm -f "$out"
  osascript - "$f" "$out" <<'AS'
on run argv
  tell application "Microsoft Word"
    open (POSIX file (item 1 of argv))
    set d to active document
    save as d file name (item 2 of argv) file format format PDF
    close d saving no
  end tell
end run
AS
done
