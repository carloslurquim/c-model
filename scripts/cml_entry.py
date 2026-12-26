"""PyInstaller entry point for the C-Model bundle."""

import multiprocessing
import sys

from cmodel.__main__ import main

multiprocessing.freeze_support()
sys.exit(main())
