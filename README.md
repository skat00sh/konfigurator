# Configurator

A terminal UI tool for viewing and editing config files in a directory.

## Features

- 🔍 Automatically finds all config files in a directory (files matching `.*config.*` pattern)
- 📋 Sidebar navigation with list of all found config files
- ✏️ Built-in text editor for viewing and editing config files
- 💾 Save and reload functionality
- ⌨️ Keyboard shortcuts for quick navigation

## Installation

### Install from PyPI (once published)
```bash
pip install konfigurator
```

### Install from source
```bash
# Clone the repository
git clone https://github.com/yourusername/konfigurator.git
cd konfigurator

# Install in development mode
pip install -e .

# Or install normally
pip install .
```

## Usage

After installation, use the `konfigurator` command:

```bash
konfigurator <directory_path>
```

### Custom Pattern

You can specify a custom regex pattern to match config files:

```bash
python configurator.py /path/to/directory --pattern ".*\.conf$"
```

## Keyboard Shortcuts

- `Q` - Quit the application
- `S` - Save the current file
- `R` - Reload the current file from disk
- `↑/↓` - Navigate through the file list
- `Tab` - Switch between file list and editor

## UI Layout

- **Left Sidebar**: List of all found config files
- **Main Area**: 
  - File info bar (shows current file path, line count, character count)
  - Text editor with line numbers
  - Save/Reload buttons
  - Status bar (shows messages and errors)

## Example

```bash
# Find and edit config files in the current directory
python configurator.py .

# Find and edit config files in a specific directory
python configurator.py /etc
```

