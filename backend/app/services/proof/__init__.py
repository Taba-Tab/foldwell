"""The page "Try to break it": eight attacks on the real app, each in its own temporary copy of the company."""

from app.services.proof.cards import CARDS, Card
from app.services.proof.messages import attack_words
from app.services.proof.runs import records, start

__all__ = ["CARDS", "Card", "attack_words", "records", "start"]
