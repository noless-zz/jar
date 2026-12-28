# The git commit the firmware was built from, for the line it prints at power-up ("-dirty": with unsaved changes).
import subprocess

Import("env", "projenv")  # noqa: F821 — PlatformIO's

try:
    version = subprocess.check_output(["git", "describe", "--always", "--dirty", "--exclude=*"], text=True,
                                      cwd=env["PROJECT_DIR"], stderr=subprocess.DEVNULL).strip()  # noqa: F821
except (OSError, subprocess.CalledProcessError):
    version = "unknown"
projenv.Append(CPPDEFINES=[("FW_VERSION", env.StringifyMacro(version))])  # noqa: F821
