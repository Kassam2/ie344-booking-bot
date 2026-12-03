"""Vercel entry point: Vercel's Python runtime serves the ASGI `app` found here."""
import logging

from bookingbot.web import create_app

logging.basicConfig(level=logging.INFO)
app = create_app()
