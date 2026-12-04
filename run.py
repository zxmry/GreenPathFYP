"""Local entry point: python run.py  (set FLASK_DEBUG=1 for debug mode)."""

import os

import config
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=config.DEBUG, port=int(os.environ.get("PORT", 5000)))
