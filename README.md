# VNED 2 for Windows

VNED is a line-oriented programming language with a console, script runner, module loader and source packager. The original VNED.zip is an archive of the previous prototype. Use the new installer or run vned.py from this checkout.

## Install and run

Run **VNED-Setup-2.0.0.exe** on Windows x64. Setup includes the command line launcher, interpreter, private Python runtime and examples. It uses the current user's LocalAppData Programs folder and registers the VNED Start menu shortcut and App Paths entry. No admin rights or system Python are needed. Open VNED from Start for the interactive prompt, or use PowerShell.

~~~powershell
$vned = "$env:LOCALAPPDATA\Programs\VNED\vned.exe"
& $vned --version
& $vned "$env:LOCALAPPDATA\Programs\VNED\examples\main.vned"
& $vned --pack .\examples demo.vnedpack
& $vned demo.vnedpack
~~~

Setup offers **Open with** handlers under HKCU\Software\Classes for .vned and .vn scripts, .vnedpack bundles and .vfdn data packages. Existing defaults are preserved. If Windows asks, choose VNED in Default apps. Uninstall via Installed apps. Keep your own projects outside the install directory.

Explorer asks before running source or bundles. Only run trusted code. Programs can prompt for input, consume resources and overwrite local data files. The interpreter does not provide an isolation boundary. A .vfdn file is only inspected, including inventory checks and per-file SHA-256 verification. No packaged application is executed or installed. Use download.net to install reviewed apps.

## First program

Save as report.vn or enter the lines at the prompt.

~~~text
DEF double(value)
    RETURN value * 2
END
SET results []
FOR i IN range(1, 5)
    APPEND results double(i)
END
IF sum(results) > 10
    PRINT "Total: " + str(sum(results))
ELSE
    PRINT "Try a longer range."
END
~~~

This prints Total: 20. Commands and function names ignore case. Variable names are case-sensitive. One command goes on each line. Indentation is optional. Start a comment line with # or //. Close each block with END. Use EXIT to leave the program or console.

## Reference

| Form | Meaning |
|---|---|
| SET x 3, ADD x 2 | Assign or add to a variable. SET also accepts an equals sign. |
| INPUT name "Name? ", PRINT name | Read a line of text, display an expression. |
| IF test … ELSE … END | Choose a block. ELSE is optional. IF test THEN command runs a single instruction. |
| WHILE test … END, FOR x IN items … END | Iterate with BREAK and CONTINUE. WHILE test DO command works on one line. |
| DEF f(x, y) … RETURN x+y … END | Declare a function with local assignments and access to globals. CALL f(1,2) discards the result. The legacy DEF hello PRINT "Hi" and bare hello calls also work. |
| TRY … CATCH problem … END | Handle runtime errors using the diagnostic string in problem. Syntax errors stop parsing. |
| APPEND items value | Append a value to a list. |
| PUT items, index, value | Update a list element or dictionary entry. |
| READ text "notes.txt", WRITE "notes.txt", text | Read or replace UTF-8 files next to the script or bundle. Use plain .txt, .json or .csv filenames. |
| IMPORT utilities | Load utilities.vned once into global scope. VNED INSTALL utilities is equivalent. |
| LEN value, RANDOM 1 6 | Legacy commands that print a length or random integer. |

Expressions include quoted strings, numbers, true, false, null, lists, dictionaries, indexing and slices. Use + - * / // % **, comparisons, in, not in, and, or, not. The global args list holds command line arguments after the script filename. Calls use positional arguments. Built-ins include input, str, int, float, bool, list, len, range, sorted, min, max, sum, abs, sqrt, round, random, upper, lower, strip, replace, split, join, keys, values, json and parse. For example, join(", ", ["blue", "green"]) returns "blue, green". range excludes its upper bound.

## Packages and development

A .vnedpack is a ZIP of top-level .vned modules with a required main.vned entry point. Use simple identifier filenames. Source is read in memory with a limit of 256 modules and 8 MiB total. Modules resolve inside the bundle. Use a new output filename for each build.

From source use Python 3.11 or newer. Run python vned.py examples/main.vned and python -m unittest discover -s tests -v. To produce the x64 installer, put Go and NSIS 3 with amd64 support on PATH and run python windows/build.py. This downloads the pinned Python x64 NuGet distribution, verifies its SHA-256 and creates dist/VNED-Setup-2.0.0.exe. The Python license is included in runtime/LICENSE.txt. VNED is distributed under the repository GPL license.
