#!/usr/bin/env python3
"""
Configurator - A terminal UI tool for viewing and editing config files.
"""

import re
import sys
from pathlib import Path
from typing import List, Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.widgets import (
    Button,
    Footer,
    Header,
    Label,
    ListItem,
    ListView,
    Static,
    TextArea,
)


class ConfigFileFinder:
    """Find all config files in a directory."""

    def __init__(self, directory: Path, pattern: str = r".*config.*"):
        self.directory = Path(directory)
        self.pattern = re.compile(pattern, re.IGNORECASE)

    def find_config_files(self) -> List[Path]:
        """Find all files matching the config pattern, excluding hidden directories."""
        config_files = []
        if not self.directory.exists():
            return config_files

        for file_path in self.directory.rglob("*"):
            # Skip if file is in a hidden directory (any part of path starts with ".")
            if any(part.startswith(".") for part in file_path.parts):
                continue

            # Skip if file is in a directory starting with "__" (like __pycache__)
            if any(part.startswith("__") for part in file_path.parts):
                continue

            if file_path.is_file() and self.pattern.search(file_path.name):
                config_files.append(file_path)

        return sorted(config_files)


class ConfigFileListItem(ListItem):
    """List item for a config file."""

    def __init__(self, file_path: Path, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.file_path = file_path

    def compose(self):
        yield Label(self.file_path.name, classes="file-name")


class ConfiguratorApp(App):
    """Main application for the configurator."""

    CSS = """
    Screen {
        background: $surface;
    }

    #sidebar {
        width: 25%;
        border-right: wide $primary;
        background: $panel;
    }

    #sidebar-title {
        text-align: center;
        padding: 1;
        background: $primary;
        color: $text;
        text-style: bold;
    }

    #file-list {
        height: 1fr;
        border: solid $primary;
    }

    #main-content {
        width: 1fr;
        height: 1fr;
    }

    #editor-container {
        height: 1fr;
        border: solid $primary;
        padding: 1;
    }

    #file-info {
        height: 3;
        border-bottom: solid $primary;
        padding: 1;
        background: $panel;
        text-style: bold;
    }

    #editor {
        height: 1fr;
    }

    .file-name {
        text-style: bold;
        padding: 1;
    }

    ListView:focus > ListItem.--highlight {
        background: $primary 50%;
    }

    #status-bar {
        height: 1;
        border-top: solid $primary;
        padding: 1;
        background: $panel;
    }

    #button-bar {
        height: 3;
        border-top: solid $primary;
    }

    Button {
        margin: 0 1;
    }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit", priority=True),
        Binding("s", "save", "Save", priority=True),
        Binding("r", "reload", "Reload", priority=True),
        Binding("left", "focus_file_list", "Focus File List", priority=True),
        Binding("right", "focus_editor", "Focus Editor", priority=True),
        Binding("escape", "exit_edit_mode", "Exit Edit Mode", priority=True),
    ]

    def __init__(self, config_files: List[Path], *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config_files = config_files
        self.current_file: Optional[Path] = None
        self.original_content: str = ""
        self.editor_read_only: bool = True  # Track if editor is in read-only mode

    def compose(self) -> ComposeResult:
        """Create child widgets for the app."""
        yield Header()
        with Horizontal():
            # Left sidebar with file list
            with Vertical(id="sidebar"):
                yield Label("Config Files", id="sidebar-title")
                yield ListView(id="file-list")
            # Main content area
            with Vertical(id="main-content"):
                yield Static(id="file-info")
                with Container(id="editor-container"):
                    yield TextArea(id="editor", language="text", show_line_numbers=True)
                with Horizontal(id="button-bar"):
                    yield Button("Save", id="save-btn", variant="primary")
                    yield Button("Reload", id="reload-btn", variant="default")
                yield Static(id="status-bar")

        yield Footer()

    def on_mount(self) -> None:
        """Called when app starts."""
        file_list = self.query_one("#file-list", ListView)

        # Populate file list
        for file_path in self.config_files:
            item = ConfigFileListItem(file_path, id=f"file-{hash(file_path)}")
            file_list.append(item)

        # Select first file if available
        if self.config_files:
            self.call_after_refresh(self._select_first_file)

    def _select_first_file(self) -> None:
        """Select and load the first file after the list is populated."""
        file_list = self.query_one("#file-list", ListView)
        if self.config_files and len(file_list.children) > 0:
            file_list.highlighted = 0
            self.load_file(self.config_files[0])
            # Focus on file list initially
            file_list.focus()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        """Handle file selection from ListView."""
        item = event.item
        if isinstance(item, ConfigFileListItem) and hasattr(item, "file_path"):
            self.load_file(item.file_path)

    def load_file(self, file_path: Path) -> None:
        """Load a file into the editor."""
        try:
            content = file_path.read_text(encoding="utf-8")
            self.current_file = file_path
            self.original_content = content

            # Update file info with full path as title
            file_info = self.query_one("#file-info", Static)
            file_info.update(
                f"📄 {file_path} | {len(content.splitlines())} lines | {len(content)} chars"
            )

            # Update app title with file path
            self.title = f"Configurator - {file_path}"

            # Update editor - always start in read-only mode when loading a new file
            editor = self.query_one("#editor", TextArea)
            editor.text = content
            editor.read_only = True
            self.editor_read_only = True

            # Update status
            status = self.query_one("#status-bar", Static)
            status.update(
                "File loaded. [←→] Switch panes | [Enter] Edit | [ESC] Exit edit | [S] Save | [Q] Quit"
            )

        except Exception as e:
            status = self.query_one("#status-bar", Static)
            status.update(f"❌ Error loading file: {e}")

    def action_save(self) -> None:
        """Save the current file."""
        if not self.current_file:
            status = self.query_one("#status-bar", Static)
            status.update("No file selected.")
            return

        try:
            editor = self.query_one("#editor", TextArea)
            content = editor.text

            self.current_file.write_text(content, encoding="utf-8")
            self.original_content = content

            status = self.query_one("#status-bar", Static)
            status.update(f"✅ Saved: {self.current_file.name}")

        except Exception as e:
            status = self.query_one("#status-bar", Static)
            status.update(f"❌ Error saving file: {e}")

    def action_reload(self) -> None:
        """Reload the current file."""
        if self.current_file:
            self.load_file(self.current_file)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle button presses."""
        if event.button.id == "save-btn":
            self.action_save()
        elif event.button.id == "reload-btn":
            self.action_reload()

    def action_focus_file_list(self) -> None:
        """Focus the file list in the left pane."""
        file_list = self.query_one("#file-list", ListView)
        file_list.focus()
        # Ensure there's a highlighted item
        if file_list.highlighted is None and len(self.config_files) > 0:
            file_list.highlighted = 0
        status = self.query_one("#status-bar", Static)
        status.update(
            "File list focused. Use [↑↓] to navigate, [Enter] to select, [→] to switch to editor."
        )

    def action_focus_editor(self) -> None:
        """Focus the editor in the right pane."""
        editor = self.query_one("#editor", TextArea)
        editor.focus()
        status = self.query_one("#status-bar", Static)
        if self.editor_read_only:
            status.update(
                "Editor focused (read-only). [Enter] to edit, [←] to switch to file list."
            )
        else:
            status.update(
                "Editor in edit mode. [ESC] to exit edit mode, [←] to switch to file list."
            )

    def action_enter_edit_mode(self) -> None:
        """Enter edit mode for the editor."""
        editor = self.query_one("#editor", TextArea)
        editor.read_only = False
        editor.focus()
        self.editor_read_only = False
        status = self.query_one("#status-bar", Static)
        status.update("Edit mode active. [ESC] to exit edit mode.")

    def action_exit_edit_mode(self) -> None:
        """Exit edit mode for the editor."""
        editor = self.query_one("#editor", TextArea)
        if not self.editor_read_only:
            editor.read_only = True
            self.editor_read_only = True
            status = self.query_one("#status-bar", Static)
            status.update(
                "Edit mode exited. [Enter] to edit again, [S] to save, [←] to switch to file list."
            )
            # Keep focus on editor
            editor.focus()

    def action_quit(self) -> None:
        """Quit the application."""
        editor = self.query_one("#editor", TextArea)
        if editor.text != self.original_content:
            # Could add a confirmation dialog here
            pass
        self.exit()


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="A terminal UI tool for viewing and editing config files."
    )
    parser.add_argument(
        "directory",
        type=str,
        help="Directory path to search for config files",
    )
    parser.add_argument(
        "--pattern",
        type=str,
        default=r".*config.*",
        help='Regex pattern to match config files (default: ".*config.*")',
    )

    args = parser.parse_args()

    # Find config files
    finder = ConfigFileFinder(Path(args.directory), args.pattern)
    config_files = finder.find_config_files()

    if not config_files:
        print(f"No config files found in {args.directory}")
        print(f"Pattern used: {args.pattern}")
        sys.exit(1)

    print(f"Found {len(config_files)} config file(s):")
    for f in config_files:
        print(f"  - {f}")

    # Run the app
    app = ConfiguratorApp(config_files)
    app.run()


if __name__ == "__main__":
    main()
