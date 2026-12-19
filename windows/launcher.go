// Windows console entry point. Pass arguments directly, without a shell.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

func main() {
	exe, err := os.Executable()
	if err != nil {
		panic(err)
	}
	runtime := filepath.Join(filepath.Dir(exe), "runtime")
	args := append([]string{"-I", "-B", "-X", "utf8", filepath.Join(runtime, "vned.py")}, os.Args[1:]...)
	cmd := exec.Command(filepath.Join(runtime, "python.exe"), args...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	if err := cmd.Run(); err != nil {
		if exit, ok := err.(*exec.ExitError); ok {
			os.Exit(exit.ExitCode())
		}
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
