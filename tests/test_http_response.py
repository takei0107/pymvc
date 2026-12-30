import io

from pymvc import Headers, PyMVCHTTPResponse


def make_params(values):
    params = Headers.Params()
    for key, value in values.items():
        params.add(key, value)
    return params


def test_response_properties_return_code_phrase_and_headers():
    response = PyMVCHTTPResponse(201, 'Created')

    assert response.code == 201
    assert response.phrase == 'Created'
    assert response.headers.items() == []


def test_response_accepts_none_headers_as_empty_message():
    response = PyMVCHTTPResponse(200, 'OK', None)

    assert response.headers.items() == []


def test_response_accepts_empty_headers():
    response = PyMVCHTTPResponse(200, 'OK', Headers())

    assert response.headers.items() == []


def test_response_message_contains_multiple_headers_and_parameters():
    headers = Headers()
    headers.add('Content-Type', 'text/plain')
    headers.add(
        'Content-Disposition',
        'attachment',
        make_params({'filename': 'report.txt'}),
    )
    response = PyMVCHTTPResponse(200, 'OK', headers)

    assert response.headers.get('Content-Type') == 'text/plain'
    assert response.headers.get('Content-Disposition') == (
        'attachment; filename="report.txt"'
    )
    assert len(response.headers.items()) == 2


def test_response_accepts_headers_params_when_building_message_headers():
    headers = Headers()
    headers.add(
        'Set-Cookie',
        'session=abc',
        make_params({'path': '/', 'httponly': None}),
    )

    response = PyMVCHTTPResponse(302, 'Found', headers)

    assert response.headers.get('Set-Cookie') == (
        'session=abc; path="/"; httponly'
    )


def test_copy_data_copies_entire_response_body_to_destination():
    body = b'response body'
    response = PyMVCHTTPResponse(200, 'OK', data_reader=io.BytesIO(body))
    destination = io.BytesIO()

    response.copyData(destination)

    assert destination.getvalue() == body


def test_generate_chunks_uses_requested_chunk_size():
    body = b'abcdefghij'
    response = PyMVCHTTPResponse(200, 'OK', data_reader=io.BytesIO(body))

    assert list(response.generateChunks(chunk_size=4)) == [
        b'abcd',
        b'efgh',
        b'ij',
    ]


def test_generate_chunks_returns_no_chunks_for_empty_body():
    response = PyMVCHTTPResponse(200, 'OK', data_reader=io.BytesIO())

    assert list(response.generateChunks()) == []
