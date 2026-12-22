"""Run while the image is built: python -m app.prepare_samples"""

from app import manuals

manuals.save_sample_passages()
