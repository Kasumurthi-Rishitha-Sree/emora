"""Local SMTP sink for tests: accepts mail and appends the DECODED message to a log file
(like a real mail client would show it). Nothing leaves the machine."""
import email
import email.policy
import sys
import time

from aiosmtpd.controller import Controller


class Handler:
    def __init__(self, path):
        self.path = path

    async def handle_DATA(self, server, session, envelope):
        msg = email.message_from_bytes(envelope.content, policy=email.policy.default)
        body = msg.get_body(preferencelist=("plain",))
        text = body.get_content() if body else ""
        with open(self.path, "a") as f:
            f.write(f"---- MESSAGE to={','.join(envelope.rcpt_tos)}\nSubject: {msg['subject']}\n{text}\n")
        return "250 OK"


if __name__ == "__main__":
    c = Controller(Handler(sys.argv[2]), hostname="127.0.0.1", port=int(sys.argv[1]))
    c.start()
    while True:
        time.sleep(3600)
