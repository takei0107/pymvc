import pytest

from pymvc import Html, Json, View
from pymvc.pymvc import RenderException


def test_html_content_type_is_text_html():
    view = Html(lambda: '<p>Hello</p>', {})

    assert view.contentType == 'text/html'


def test_json_content_type_is_application_json():
    view = Json(lambda: '{"message": "hello"}', {})

    assert view.contentType == 'application/json'


@pytest.mark.parametrize(
    ('view_type', 'renderer', 'data', 'expected'),
    [
        (
            Html,
            lambda name: f'<p>{name}</p>',
            {'name': 'Ada'},
            b'<p>Ada</p>',
        ),
        (
            Json,
            lambda: '{"message": "こんにちは"}',
            {},
            '{"message": "こんにちは"}'.encode(),
        ),
    ],
    ids=['html', 'json'],
)
def test_html_and_json_to_reader_return_utf8_content_and_byte_length(
    view_type, renderer, data, expected
):
    view = view_type(renderer, data)

    reader, length = view.toReader()

    assert reader.read() == expected
    assert length == len(expected)


def test_view_to_reader_renders_content():
    class ConcreteView(View):
        @property
        def contentType(self) -> str:
            return 'text/plain'

    view = ConcreteView(lambda value: value, {'value': 'base view'})

    reader, length = view.toReader()

    assert reader.read() == b'base view'
    assert length == len(b'base view')


def test_view_content_type_raises_not_implemented_error():
    with pytest.raises(TypeError, match='abstract class View'):
        View(lambda: 'content', {})


def test_to_reader_wraps_renderer_exception():
    def renderer():
        raise RuntimeError('render failed')

    view = Html(renderer, {})

    with pytest.raises(
        RenderException,
        match=r'render exception occured\. class=Html',
    ) as exc_info:
        view.toReader()

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == 'render failed'
