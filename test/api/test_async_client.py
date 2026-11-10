# Copyright (c) 2025 Arista Networks, Inc.
# Use of this source code is governed by the Apache License 2.0
# that can be found in the COPYING file.

import ssl
import functools
import tempfile

import pytest
from cloudvision.api.client import AsyncCVClient, UnableToAuthenticateException
from pathlib import Path

from . import utils

pytestmark = [pytest.mark.filterwarnings(
    "ignore:Unverified HTTPS request is being made to host 'localhost'")]


@pytest.fixture
def tmp_dir_factory():
    with tempfile.TemporaryDirectory() as td:
        counter = 1
        td = Path(td)

        def factory():
            nonlocal counter
            d = td / str(counter)
            d.mkdir()
            counter += 1
            return d

        yield factory


@pytest.mark.asyncio
async def test_self_signed_requires_explicit_trust(tmp_dir_factory,
                                                   unused_tcp_port_factory):
    certs = utils.create_self_signed_cert(tmp_dir_factory())
    async with utils.grpc_server(unused_tcp_port_factory(), certs) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port)
        with pytest.raises(ssl.SSLCertVerificationError):
            await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_self_signed_insecure(tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_self_signed_cert(tmp_dir_factory())

    async with utils.grpc_server(unused_tcp_port_factory(), certs) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port, insecure=True)
        await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_self_signed_insecure_wrong_host(tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_self_signed_cert(tmp_dir_factory(), hostname='example.org')
    async with utils.grpc_server(unused_tcp_port_factory(), certs) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port, insecure=True)
        await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_self_signed_wrong_host(tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_self_signed_cert(tmp_dir_factory(), hostname='example.org')
    async with utils.grpc_server(unused_tcp_port_factory(), certs) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port)
        with pytest.raises(ssl.SSLCertVerificationError):
            await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_ca_cert_provided(tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_ca_signed_certs(tmp_dir_factory())
    async with utils.grpc_server(unused_tcp_port_factory(), certs) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port, cacert=certs.cacert)

        await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_bogus_ca_cert(tmp_dir_factory, unused_tcp_port_factory):
    realCerts = utils.create_ca_signed_certs(tmp_dir_factory())
    bogusCerts = utils.create_ca_signed_certs(tmp_dir_factory())

    async with utils.grpc_server(unused_tcp_port_factory(), bogusCerts) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port, cacert=realCerts.cacert)
        with pytest.raises(ssl.SSLCertVerificationError):
            await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_insecure(tmp_dir_factory, unused_tcp_port_factory):
    bogusCerts = utils.create_ca_signed_certs(tmp_dir_factory())

    async with utils.grpc_server(unused_tcp_port_factory(), bogusCerts) as (host, port):
        f = functools.partial(AsyncCVClient.from_token, utils.TEST_TOKEN, host=host,
                              port=port, insecure=True)
        await utils.assert_grpc_response(f)


@pytest.mark.asyncio
async def test_user_password_self_signed_requires_explicit_trust(
        tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_self_signed_cert(tmp_dir_factory())
    port = unused_tcp_port_factory()
    async with utils.http_server(port=port, certs=certs):
        with pytest.raises(UnableToAuthenticateException):
            AsyncCVClient.from_user_credentials(username=utils.USERNAME,
                                                password=utils.PASSWORD,
                                                host='localhost', port=port)


@pytest.mark.asyncio
async def test_user_password_with_ca(tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_ca_signed_certs(tmp_dir_factory())
    port = unused_tcp_port_factory()
    async with utils.http_server(port=port, certs=certs):
        client = AsyncCVClient.from_user_credentials(username=utils.USERNAME,
                                                     password=utils.PASSWORD, host='localhost',
                                                     port=port, cacert=certs.cacert)
        assert client.token == utils.TEST_TOKEN


@pytest.mark.asyncio
async def test_user_password_wrong_ca_cert(tmp_dir_factory, unused_tcp_port_factory):
    realCert = utils.create_ca_signed_certs(tmp_dir_factory())
    bogusCert = utils.create_ca_signed_certs(tmp_dir_factory())

    port = unused_tcp_port_factory()
    async with utils.http_server(port=port, certs=bogusCert):
        with pytest.raises(UnableToAuthenticateException):
            AsyncCVClient.from_user_credentials(username=utils.USERNAME,
                                                password=utils.PASSWORD, host='localhost',
                                                port=port, cacert=realCert.cacert)


@pytest.mark.asyncio
async def test_user_password_wrong_ca_cert_insecure(tmp_dir_factory, unused_tcp_port_factory):
    bogusCert = utils.create_ca_signed_certs(tmp_dir_factory())

    port = unused_tcp_port_factory()
    async with utils.http_server(port=port, certs=bogusCert):
        client = AsyncCVClient.from_user_credentials(username=utils.USERNAME,
                                                     password=utils.PASSWORD, host='localhost',
                                                     port=port,
                                                     insecure=True)
        assert client.token == utils.TEST_TOKEN


@pytest.mark.asyncio
async def test_user_password_wrong_password(tmp_dir_factory, unused_tcp_port_factory):
    certs = utils.create_ca_signed_certs(tmp_dir_factory())

    port = unused_tcp_port_factory()
    async with utils.http_server(port=port, certs=certs):
        with pytest.raises(UnableToAuthenticateException):
            AsyncCVClient.from_user_credentials(username=utils.USERNAME,
                                                password='wrong', host='localhost',
                                                port=port, cacert=certs.cacert)


def test_login_timeout_and_token_validation():
    from unittest.mock import MagicMock, patch
    from urllib3.exceptions import MaxRetryError, NewConnectionError, ReadTimeoutError

    with patch("cloudvision.api.client.urllib3.PoolManager") as pool_type:
        pool = pool_type.return_value.__enter__.return_value
        pool.request.side_effect = ReadTimeoutError(None, "/login", "slow login")
        with pytest.raises(UnableToAuthenticateException) as failure:
            AsyncCVClient.from_user_credentials("user", "password", "host", timeout=0.1)
        assert isinstance(failure.value.__cause__, ReadTimeoutError)
        assert pool.request.call_args.kwargs["timeout"].total == 0.1
        retries = pool.request.call_args.kwargs["retries"]
        for error in (NewConnectionError(None, "connection failed"),
                      ReadTimeoutError(None, "/login", "slow login")):
            with pytest.raises((MaxRetryError, ReadTimeoutError)):
                retries.increment(method="POST", error=error)
        redirect = MagicMock(status=307)
        redirect.get_redirect_location.return_value = "/login"
        for _ in range(3):
            retries = retries.increment(method="POST", response=redirect)
        with pytest.raises(MaxRetryError):
            retries.increment(method="POST", response=redirect)

        pool.request.side_effect = None
        pool.request.return_value = MagicMock(status=200)
        for token in (None, "", "   ", 42):
            pool.request.return_value.json.return_value = {"sessionId": token}
            with pytest.raises(UnableToAuthenticateException, match="session token"):
                AsyncCVClient.from_user_credentials("user", "password", "host")
