"""Example runner that calls no model: it returns the answer written in config.json. Useful for trying the loop.

    "runner": {"use": "canned", "answer": {"ops": [], "news": ""}}

A real runner of this shape would send `prompt` to an HTTP API and return the reply text.
"""
import json

TITLE = 'Canned answer'
NEEDS = 'answer: the JSON object to return'


def ask(prompt, cfg):
    return json.dumps(cfg.get('answer') or {'ops': [], 'news': ''}, ensure_ascii=False)
