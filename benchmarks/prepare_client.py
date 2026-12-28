"""Adapt only the pinned Fang request client's workload and validation."""
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
def replace_once(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f"reviewed generator anchor changed: {old!r}")
    source = source.replace(old, new, 1)

replace_once('switch name {', 'switch name {\n\tcase "atuin-health":\n\t\treturn workload{"/healthz", "application/json", `{"status":"healthy"}`}, true')
replace_once('if _, err := io.ReadFull(response.Body, data); err != nil {', '''if want.path == "/healthz" && (response.Header.Get("Atuin-Version") != "18.29.0" ||
        response.Header.Get("X-Clacks-Overhead") != "GNU Terry Pratchett, Kris Nova") {
        return fmt.Errorf("Atuin health protocol header mismatch")
    }
    if _, err := io.ReadFull(response.Body, data); err != nil {''')
replace_once('if plan != nil {\n\t\tout.CPUNS = processCPU() - cpu\n\t}', 'out.CPUNS = processCPU() - cpu')
Path(sys.argv[2]).write_text("// Temporary adaptation of Rattle-Fang benchmark client 220018c3.\n"
    "// SPDX-License-Identifier: Apache-2.0\n" + source)
