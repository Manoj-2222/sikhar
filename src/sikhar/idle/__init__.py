"""
Sikhar Desktop IDLE (Tkinter)
Native desktop IDE & interactive shell inspired by Python IDLE.
Zero external dependencies — runs with no browser and no network ports.
"""

from .app import launch_idle, SikharShellEngine

__all__ = ["launch_idle", "SikharShellEngine"]
