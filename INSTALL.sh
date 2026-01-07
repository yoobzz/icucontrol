#!/bin/bash
# LedFX 3D Preview - Installation Script

set -e

echo "======================================"
echo "LedFX 3D Preview - Installation"
echo "======================================"
echo ""

# Check Python version
echo "Checking Python version..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
    echo "✓ Found Python $PYTHON_VERSION"
else
    echo "✗ Python 3 not found. Please install Python 3.8 or higher."
    exit 1
fi

# Check if we're in the right directory
if [ ! -f "led_server.py" ]; then
    echo "✗ Error: led_server.py not found. Please run this script from the project root."
    exit 1
fi

# Create virtual environment (optional but recommended)
echo ""
read -p "Create virtual environment? (recommended) [Y/n]: " create_venv
create_venv=${create_venv:-Y}

if [[ $create_venv =~ ^[Yy]$ ]]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
    echo "✓ Virtual environment created"
    
    echo "Activating virtual environment..."
    source venv/bin/activate
    echo "✓ Virtual environment activated"
fi

# Install dependencies
echo ""
echo "Installing Python dependencies..."
pip install -r requirements.txt
echo "✓ Dependencies installed"

# Run tests
echo ""
echo "Running geometry tests..."
python3 test_geometry.py
echo ""

# Success message
echo "======================================"
echo "✓ Installation Complete!"
echo "======================================"
echo ""
echo "Quick Start:"
echo ""
echo "  1. Run demo mode:"
echo "     python3 led_server.py --demo"
echo ""
echo "  2. Open browser:"
echo "     http://localhost:5000"
echo ""
echo "  3. Try different geometries:"
echo "     python3 led_server.py --demo --geometry cube"
echo "     python3 led_server.py --demo --geometry helix"
echo "     python3 led_server.py --demo --geometry star"
echo ""
echo "Documentation:"
echo "  - README.md          - Overview"
echo "  - QUICKSTART.md      - Getting started"
echo "  - ARCHITECTURE.md    - Technical details"
echo "  - EXTENDING.md       - Customization"
echo ""
echo "Enjoy! 🎨✨"
echo ""



