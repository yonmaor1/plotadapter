"""A simple HTTP file receiver."""

import os
import sys
import subprocess
from pathlib import Path
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, HTTPServer

PLOTTER_PORT = '/dev/ttyUSB0' # make this not hard coded later

class FileHandler(BaseHTTPRequestHandler):
    """Receive a file in the request body and print its contents."""

    def do_POST(self) -> None:
        """Read the complete request body, print it, and send a happy response."""
        content_type = self.headers.get("Content-Type", "")
        content_length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(content_length)

        # sys.stdout.buffer.write(body)
        # sys.stdout.buffer.flush()
        if "multipart/form-data" in content_type:
            # Reconstruct raw MIME message so BytesParser can parse headers & parts
            raw_message = f"Content-Type: {content_type}\r\n\r\n".encode("utf-8") + body
            msg = BytesParser(policy=default).parsebytes(raw_message)

            for part in msg.iter_parts():
                filename = part.get_filename()
                if filename:
                    _, ext = os.path.splitext(filename)
                    file_bytes = part.get_payload(decode=True)
                    if "hpgl" not in ext.lower():
                        raise ValueError(
                            f"Received file with unsupported extension: {ext}, expected .hpgl"
                        )
        file = Path(filename)
        file_path = file.resolve()
        file.write_text(file_bytes.decode('utf-8'))

        hpplot_cmd = f'hpplot --baud-rate 9600 --velocity 15.5 --nano {PLOTTER_PORT} {file_path}'
        print(hpplot_cmd)
        response = subprocess.run(
            hpplot_cmd,
            shell=True,
        )

        os.remove(file_path)


        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", '')
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        """Write HTTP server logs to standard error."""
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), FileHandler).serve_forever()
