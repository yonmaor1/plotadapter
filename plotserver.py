"""A simple HTTP file receiver."""

import os
import sys
import subprocess
import tempfile
import pty
import fcntl
import struct
import termios
import errno
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, HTTPServer

PLOTTER_PORT = '/dev/ttyUSB0' # make this not hard coded later

winsize = struct.pack("HHHH", 24, 80, 0, 0)

class FileHandler(BaseHTTPRequestHandler):
    """Receive a file in the request body and print its contents."""

    protocol_version = "HTTP/1.1"  # Required for chunked encoding

    def do_POST(self) -> None:
        """Read the complete request body, print it, and send a happy response."""
        if self.headers.get("Expect", "").lower() == "100-continue":
            self.send_response_only(100)
            self.end_headers()

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            self.send_error(400, "Empty request body")
            return

        with tempfile.NamedTemporaryFile(delete=False, suffix='.hpgl') as tmp:
            remaining = content_length
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                tmp.write(chunk)
                remaining -= len(chunk)
            file_path = tmp.name       
        
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            print(content)

        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        hpplot_cmd = ['hpplot', '--baud-rate', '9600', '--velocity', '15.5', '--nano', PLOTTER_PORT, file_path]
        print(' '.join(hpplot_cmd))


        m_fd, s_fd = pty.openpty()
        fcntl.ioctl(s_fd, termios.TIOCSWINSZ, winsize)

        proc = subprocess.Popen(
            hpplot_cmd,
            stdin=s_fd,
            stdout=s_fd,
            stderr=s_fd,
            close_fds=True,
            bufsize=1,
            text=True,
        ) 

        os.close(s_fd)

        try:
            while True:
                try:
                    data = os.read(m_fd, 1024)
                    if not data:
                        break
                    self._write_chunk(data)
                except OSError as e:
                    if e.errno == errno.EIO:
                        break
                    raise
        except BrokenPipeError:
            proc.terminate()
        finally:
            os.close(m_fd)
            print('process state: ' + str(proc.poll()))
            proc.wait()
        
        # Send final 0-length chunk to close the HTTP response
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()        

        os.remove(file_path)

    def _write_chunk(self, data: bytes):
        if not data:
            return
        # TODO: make progress bars not write on new line
        chunk = f"{len(data):X}\r\n".encode("ascii") + data + b"\r\n"
        self.wfile.write(chunk)
        self.wfile.flush()

    def log_message(self, format: str, *args: object) -> None:
        """Write HTTP server logs to standard error."""
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), FileHandler).serve_forever()
