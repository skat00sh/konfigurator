#!/usr/bin/env python3
"""
Configurator - A terminal UI tool for viewing and editing config files.
"""

import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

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


def detect_language(file_path: Path) -> str:
    """Detect programming language from file extension for syntax highlighting."""
    extension_map = {
        ".py": "python",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".json": "json",
        ".toml": "toml",
        ".ini": "ini",
        ".cfg": "ini",
        ".conf": "ini",
        ".xml": "xml",
        ".html": "html",
        ".css": "css",
        ".js": "javascript",
        ".ts": "typescript",
        ".sh": "bash",
        ".bash": "bash",
        ".zsh": "bash",
        ".md": "markdown",
        ".sql": "sql",
        ".dockerfile": "dockerfile",
        ".env": "bash",  # .env files are often shell-like
    }

    suffix = file_path.suffix.lower()
    return extension_map.get(suffix, "text")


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
        Binding("f", "fold_current", "Fold Dictionary", priority=True),
        Binding("u", "unfold_current", "Unfold Dictionary", priority=True),
    ]

    def __init__(self, config_files: List[Path], *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config_files = config_files
        self.current_file: Optional[Path] = None
        self.original_content: str = ""
        self.editor_read_only: bool = True  # Track if editor is in read-only mode
        self.folded_regions: Set[Tuple[int, int]] = (
            set()
        )  # Track (start_line, end_line) folded regions
        self.current_language: str = "text"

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
            self.folded_regions.clear()  # Reset folded regions when loading new file

            # Detect language for syntax highlighting
            language = detect_language(file_path)
            self.current_language = language

            # Update file info with full path as title
            file_info = self.query_one("#file-info", Static)
            file_info.update(
                f"📄 {file_path} | {len(content.splitlines())} lines | {len(content)} chars | {language.upper()}"
            )

            # Update app title with file path
            self.title = f"Configurator - {file_path}"

            # Update editor - always start in read-only mode when loading a new file
            editor = self.query_one("#editor", TextArea)

            # Set language FIRST (before text) for syntax highlighting to work
            editor.language = language
            # Then set the content
            editor.text = content
            # Finally set read-only mode
            editor.read_only = True
            self.editor_read_only = True

            # Update status
            status = self.query_one("#status-bar", Static)
            status.update(
                "File loaded. [←→] Switch | [Enter] Edit | [ESC] Exit edit | [F] Fold | [U] Unfold | [S] Save | [Q] Quit"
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

            # Get content from editor (which may have user edits)
            content = editor.text

            # If we have folded regions, we can't reliably save edited content
            # because the folded content is hidden. Warn user to unfold first.
            if self.folded_regions:
                status = self.query_one("#status-bar", Static)
                status.update("⚠️ Please unfold all regions ([U]) before saving edits")
                return

            # Save the content
            self.current_file.write_text(content, encoding="utf-8")
            # Update original content to match what we saved
            self.original_content = content
            # Reload to refresh display
            self.load_file(self.current_file)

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

    def _find_dict_at_cursor(
        self, lines: List[str], cursor_line: int
    ) -> Optional[Tuple[int, int]]:
        """Find dictionary/object boundaries at the cursor line for JSON, Python, or YAML."""
        if cursor_line >= len(lines):
            return None

        current_line = lines[cursor_line]
        language = self.current_language

        # JSON: Find { ... } block
        if language == "json":
            if "{" in current_line:
                start_line = cursor_line
                brace_count = 0
                in_string = False
                escape_next = False

                # Find the opening brace
                for i, char in enumerate(current_line):
                    if escape_next:
                        escape_next = False
                        continue
                    if char == "\\":
                        escape_next = True
                        continue
                    if char == '"' and not escape_next:
                        in_string = not in_string
                    if not in_string and char == "{":
                        brace_count = 1
                        break

                if brace_count == 0:
                    return None

                # Find matching closing brace
                for line_idx in range(start_line, len(lines)):
                    line = lines[line_idx]
                    for char in line:
                        if escape_next:
                            escape_next = False
                            continue
                        if char == "\\":
                            escape_next = True
                            continue
                        if char == '"' and not escape_next:
                            in_string = not in_string
                        if not in_string:
                            if char == "{":
                                brace_count += 1
                            elif char == "}":
                                brace_count -= 1
                                if brace_count == 0:
                                    return (start_line, line_idx)
                    escape_next = False

                return None

        # Python: Find { ... } or : followed by indented block
        elif language == "python":
            # Check for dictionary
            if "{" in current_line or ":" in current_line:
                # Simple approach: find { ... } similar to JSON
                if "{" in current_line:
                    start_line = cursor_line
                    brace_count = 0
                    in_string = False
                    escape_next = False
                    quote_char = None

                    for i, char in enumerate(current_line):
                        if escape_next:
                            escape_next = False
                            continue
                        if char in ('"', "'") and not escape_next:
                            if not in_string:
                                in_string = True
                                quote_char = char
                            elif char == quote_char:
                                in_string = False
                                quote_char = None
                        if char == "\\" and in_string:
                            escape_next = True
                            continue
                        if not in_string and char == "{":
                            brace_count = 1
                            break

                    if brace_count == 0:
                        return None

                    for line_idx in range(start_line, len(lines)):
                        line = lines[line_idx]
                        for char in line:
                            if escape_next:
                                escape_next = False
                                continue
                            if char in ('"', "'") and not escape_next:
                                if not in_string:
                                    in_string = True
                                    quote_char = char
                                elif char == quote_char:
                                    in_string = False
                                    quote_char = None
                            if char == "\\" and in_string:
                                escape_next = True
                                continue
                            if not in_string:
                                if char == "{":
                                    brace_count += 1
                                elif char == "}":
                                    brace_count -= 1
                                    if brace_count == 0:
                                        return (start_line, line_idx)
                        escape_next = False

                    return None

        # YAML: Find indented block (dictionary)
        elif language == "yaml":
            # Find the indentation level of current line
            current_indent = len(current_line) - len(current_line.lstrip())
            if ":" in current_line and current_indent >= 0:
                start_line = cursor_line
                # Find all lines that are part of this dictionary (more indented)
                end_line = start_line
                for line_idx in range(start_line + 1, len(lines)):
                    line = lines[line_idx]
                    if not line.strip():  # Skip empty lines
                        continue
                    line_indent = len(line) - len(line.lstrip())
                    if line_indent <= current_indent:
                        break
                    end_line = line_idx

                if end_line > start_line:
                    return (start_line, end_line)

        return None

    def _apply_folding(self, lines: List[str]) -> List[str]:
        """Apply folding to lines based on folded_regions."""
        if not self.folded_regions:
            return lines

        result = []
        i = 0
        while i < len(lines):
            line = lines[i]
            # Check if this line starts a folded region
            folded = False
            for start, end in self.folded_regions:
                if i == start:
                    # Add the first line
                    result.append(line.rstrip())
                    # Add folding indicator
                    indent = len(line) - len(line.lstrip())
                    result.append(" " * indent + "...")
                    # Skip to end
                    i = end
                    folded = True
                    break

            if not folded:
                result.append(line)
                i += 1

        return result

    def _update_display(self) -> None:
        """Update the editor display with current folding state."""
        editor = self.query_one("#editor", TextArea)
        original_lines = self.original_content.splitlines()
        folded_lines = self._apply_folding(original_lines)
        editor.text = "\n".join(folded_lines)

    def _map_display_line_to_original(self, display_line: int) -> int:
        """Map a display line number to the original line number accounting for folding."""
        original_lines = self.original_content.splitlines()
        display_lines = self._apply_folding(original_lines)

        if display_line >= len(display_lines):
            return len(original_lines) - 1

        # Count how many original lines we've seen
        orig_idx = 0
        disp_idx = 0

        while disp_idx < display_line and orig_idx < len(original_lines):
            # Check if this line is folded
            is_fold_start = False
            for start, end in self.folded_regions:
                if orig_idx == start:
                    is_fold_start = True
                    # Skip to end
                    orig_idx = end + 1
                    disp_idx += 2  # Original line + "..."
                    break

            if not is_fold_start:
                orig_idx += 1
                disp_idx += 1

        return min(orig_idx, len(original_lines) - 1)

    def action_fold_current(self) -> None:
        """Fold the dictionary at the current cursor position."""
        editor = self.query_one("#editor", TextArea)
        if not editor.has_focus:
            status = self.query_one("#status-bar", Static)
            status.update("⚠️ Focus the editor first (press →)")
            return

        # Get cursor position in display
        cursor = editor.cursor_location
        display_line = cursor[0]

        # Map to original line number
        original_line = self._map_display_line_to_original(display_line)

        # Get original content lines
        lines = self.original_content.splitlines()

        # Find dictionary at cursor
        region = self._find_dict_at_cursor(lines, original_line)

        if region:
            start, end = region
            if (start, end) not in self.folded_regions and end > start:
                self.folded_regions.add((start, end))
                self._update_display()
                status = self.query_one("#status-bar", Static)
                status.update(f"✅ Folded lines {start+1}-{end+1} | [U] to unfold")
            else:
                status = self.query_one("#status-bar", Static)
                status.update("⚠️ Already folded")
        else:
            status = self.query_one("#status-bar", Static)
            status.update("❌ No dictionary found at cursor position")

    def action_unfold_current(self) -> None:
        """Unfold the dictionary at the current cursor position."""
        editor = self.query_one("#editor", TextArea)
        if not editor.has_focus:
            status = self.query_one("#status-bar", Static)
            status.update("⚠️ Focus the editor first (press →)")
            return

        # Get cursor position in display
        cursor = editor.cursor_location
        display_line = cursor[0]

        # Map to original line number
        original_line = self._map_display_line_to_original(display_line)

        # Find which folded region contains the cursor
        unfolded = False
        for region in list(self.folded_regions):
            start, end = region
            if start <= original_line <= end:
                self.folded_regions.remove(region)
                self._update_display()
                status = self.query_one("#status-bar", Static)
                status.update(f"✅ Unfolded lines {start+1}-{end+1} | [F] to fold")
                unfolded = True
                break

        if not unfolded:
            status = self.query_one("#status-bar", Static)
            status.update("❌ No folded region found at cursor position")

    def action_quit(self) -> None:
        """Quit the application."""
        editor = self.query_one("#editor", TextArea)
        # Check original content, not folded content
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
