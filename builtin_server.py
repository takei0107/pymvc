import logging
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urljoin

from pymvc import (
    HTTPException,
    PyMVCApplication,
    PyMVCHTTPRequest,
    PyMVCHTTPRequestHandler,
    PyMVCHTTPResponse,
)


class BuiltInServerHTTPRequestHandler(BaseHTTPRequestHandler):
    def __getPyMVCHTTPRequestHandler(self) -> PyMVCHTTPRequestHandler:
        return BuiltInServerHTTPRequestHandler._handler

    def __getLogger(self) -> logging.Logger:
        return BuiltInServerHTTPRequestHandler._logger

    def __read_data(self, content_length: int) -> bytearray:
        data = bytearray(content_length)
        self.rfile.readinto(data)
        return data

    def __build_url(self) -> str:
        base_url = f'http://{self.server.server_name}:{self.server.server_port}'
        return urljoin(base_url, self.path)

    def __create_request(self) -> PyMVCHTTPRequest:
        content_length = self.headers.get('Content-Length')
        data = None
        if content_length is not None:
            data = self.__read_data(int(content_length))

        url = self.__build_url()

        return PyMVCHTTPRequest(
            url,
            data,
            dict(self.headers.items()),
            method=self.command,
            client_address=self.client_address,
        )

    def __handleRequest(self, req: PyMVCHTTPRequest):
        req_handler = self.__getPyMVCHTTPRequestHandler()
        res = BuiltInServerHTTPResponse(req_handler.handleRequest(req))
        res.sendResponse(self)

    def do_request(self):
        try:
            self.__handleRequest(self.__create_request())
        except HTTPException as e:
            self.log_exception('HTTPException has occured.')
            self.send_error(e.code, e.phrase)
        except Exception as e:
            self.log_exception('Unhandled Exception has occured.')
            self.send_error(500, self.responses[500][0])

    def do_GET(self):
        self.do_request()

    def do_POST(self):
        self.do_request()

    def do_PUT(self):
        self.do_request()

    def do_DELETE(self):
        self.do_request()

    def log_message(self, format: str, *args: any):
        self.__getLogger().info(format, *args)

    def log_error(self, format: str, *args: any):
        self.__getLogger().error(format, *args)

    def log_exception(self, format: str, *args: any):
        self.__getLogger().exception(format, *args)


class BuiltInServerHTTPResponse:
    def __init__(self, pymvcRes: PyMVCHTTPResponse):
        self.__pymvcRes = pymvcRes

    def sendResponse(self, handler: BuiltInServerHTTPRequestHandler):
        handler.send_response(self.__pymvcRes.code, self.__pymvcRes.phrase)

        for header in self.__pymvcRes.headers.items():
            handler.send_header(*header)
        handler.end_headers()

        handler.wfile.write(self.__pymvcRes.data)


class BuiltInServer:
    def __init__(self, server_name: str, server_port: int):
        self.__server_name = server_name
        self.__server_port = server_port

    def start(self, app: PyMVCApplication):
        handler_cls = BuiltInServerHTTPRequestHandler
        handler_cls._handler = app.request_handler
        handler_cls._logger = app.logger
        self.__start_server(handler_cls)

    def __start_server(self, handler_cls):
        server_address = (self.__server_name, self.__server_port)
        server = HTTPServer(server_address, handler_cls)
        server.serve_forever()


if __name__ == '__main__':
    from pymvc import Module, View, controller, get

    @controller('/')
    class IndexController:
        @get()
        def index(self) -> View:
            def renderer(value: str) -> str:
                return f'<html><div><p>{value}</p></div></html>'

            return View(renderer, {'value': 'pymvc'})

    class IndexModule(Module):
        def controllers(self):
            return [IndexController]

    server = BuiltInServer('localhost', 8888)
    app = PyMVCApplication(IndexModule())
    server.start(app)
