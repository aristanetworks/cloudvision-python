# Copyright (c) 2023 Arista Networks, Inc.
# Use of this source code is governed by the Apache License 2.0
# that can be found in the COPYING file.

import pytest
import time
from datetime import datetime, timezone
from unittest.mock import MagicMock, PropertyMock, patch
from google.protobuf.wrappers_pb2 import BoolValue
from grpc import StatusCode, RpcError
import google.protobuf.wrappers_pb2 as pb
from google.protobuf.timestamp_pb2 import Timestamp
from arista.studio.v1 import models, services
from arista.studio.v1.studio_pb2 import StudioConfig
from cloudvision.cvlib import GetOneWithWS, getStudio
from cloudvision.cvlib.constants import MAINLINE_WS_ID
from cloudvision.cvlib.exceptions import StudioNotFoundException


rpcNotFound = RpcError()
rpcNotFound.code = lambda: StatusCode.NOT_FOUND

rpcInternal = RpcError()
rpcInternal.code = lambda: StatusCode.INTERNAL


mockState = MagicMock()
mockConfig = MagicMock()

mockStub = MagicMock()

cases = [
    # Elements in case are in the following order
    # name
    # ws in get req
    # return values for state get calls (1st for ws, 2nd for mainline)
    # expected value for the state.value attr
    # return values for config get calls (1st for ws)
    # expected value for the config.remove attr
    # expected return value
    # expected error code
    [
        "failure querying WS state",
        "test-WS-ID",
        [rpcInternal, None],
        "",
        [None],
        False,
        StatusCode.INTERNAL,
    ],
    [
        "Not found anywhere",
        "test-WS-ID",
        [rpcNotFound, rpcNotFound],
        "",
        [None],
        False,
        StatusCode.NOT_FOUND,
    ],
    [
        "failure, original query to mainline state, not there",
        MAINLINE_WS_ID,
        [rpcNotFound, None],
        "",
        [None],
        False,
        StatusCode.NOT_FOUND,
    ],
    [
        "failure querying Mainline state",
        "test-WS-ID",
        [rpcNotFound, rpcInternal],
        "",
        [None],
        False,
        StatusCode.INTERNAL,
    ],
    [
        "working case, in mainline",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [rpcNotFound],
        False,
        None,
    ],
    [
        "Failure querying WS conf",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [rpcInternal],
        True,
        StatusCode.INTERNAL,
    ],
    [
        "Deleted in WS",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [mockConfig],
        True,
        None,
    ],
    [
        "Not deleted in WS",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [mockConfig],
        False,
        None,
    ],
    [
        "Remove unset in WS",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [mockConfig],
        None,
        None,
    ],
    [
        "working case, in WS",
        "test-WS-ID",
        [mockState, None],
        "testReturnVal",
        [None],
        False,
        None,
    ],
]


@pytest.mark.parametrize('name, ws, stateReturn, stateVal, confReturn, confRm, errCode', cases)
def test_get_one(name, ws, stateReturn, stateVal, confReturn, confRm, errCode):
    mockApiClientGetter = MagicMock()
    mockStateClient = MagicMock()
    mockConfigClient = MagicMock()
    mockApiClientGetter.side_effect = [
        mockStateClient,
        mockConfigClient,
    ]
    mockGetReq = MagicMock()
    type(mockGetReq.key.workspace_id).value = PropertyMock(return_value=ws)

    # Create a mock object returning states on successive calls
    mockStateClient.GetOne = MagicMock(side_effect=stateReturn)
    # Set up the return value of the state, if present
    type(mockState).value = PropertyMock(return_value=stateVal)

    # Create a mock object returning configs
    mockConfigClient.GetOne = MagicMock(side_effect=confReturn)
    # Use a real protobuf config to preserve BoolValue truthiness semantics.
    config = StudioConfig()
    if confRm is not None:
        config.remove.CopyFrom(BoolValue(value=confRm))
    type(mockConfig).value = PropertyMock(return_value=config)

    with patch('cloudvision.cvlib.studio.getWorkspaceLastSynced',
               return_value=time.time()):
        if errCode:
            with pytest.raises(RpcError) as excInfo:
                GetOneWithWS(mockApiClientGetter, mockStub, mockGetReq, mockStub, mockGetReq)
            assert excInfo.value.code() == errCode
        else:
            val = GetOneWithWS(mockApiClientGetter, mockStub, mockGetReq, mockStub, mockGetReq)
            if confRm:
                assert val is None
            else:
                assert val == stateVal


studioCases = [
    # Elements in each case are in the following order:
    # name
    # workspace ID in the Studio request
    # state GetOne results (workspace, mainline)
    # expected value for the state.value attribute
    # config GetOne results (workspace)
    # expected value for config.remove.value (None means unset)
    # expected getStudio return value
    # expected exception type
    # expected gRPC error code (from exception or cause)
    # workspace IDs seen by state GetOne
    # workspace IDs seen by config GetOne
    # expected StudioNotFoundException details
    # whether the workspace sync time should be read
    [
        "failure querying WS state",
        "test-WS-ID",
        [rpcInternal, None],
        "",
        [None],
        False,
        None,
        RpcError,
        StatusCode.INTERNAL,
        ["test-WS-ID"],
        [],
        None,
        False,
    ],
    [
        "Not found anywhere",
        "test-WS-ID",
        [rpcNotFound, rpcNotFound],
        "",
        [None],
        False,
        None,
        StudioNotFoundException,
        StatusCode.NOT_FOUND,
        ["test-WS-ID", MAINLINE_WS_ID],
        [],
        "workspace test-WS-ID",
        True,
    ],
    [
        "failure, original query to mainline state, not there",
        MAINLINE_WS_ID,
        [rpcNotFound, None],
        "",
        [None],
        False,
        None,
        StudioNotFoundException,
        StatusCode.NOT_FOUND,
        [MAINLINE_WS_ID],
        [],
        "workspace ",
        False,
    ],
    [
        "failure querying Mainline state",
        "test-WS-ID",
        [rpcNotFound, rpcInternal],
        "",
        [None],
        False,
        None,
        RpcError,
        StatusCode.INTERNAL,
        ["test-WS-ID", MAINLINE_WS_ID],
        [],
        None,
        True,
    ],
    [
        "working case, in mainline",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [rpcNotFound],
        False,
        "testMainlineReturnVal",
        None,
        None,
        ["test-WS-ID", MAINLINE_WS_ID],
        ["test-WS-ID"],
        None,
        True,
    ],
    [
        "working case, directly in mainline",
        MAINLINE_WS_ID,
        [mockState, None],
        "testMainlineReturnVal",
        [None],
        False,
        "testMainlineReturnVal",
        None,
        None,
        [MAINLINE_WS_ID],
        [],
        None,
        False,
    ],
    [
        "Failure querying WS conf",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [rpcInternal],
        False,
        None,
        RpcError,
        StatusCode.INTERNAL,
        ["test-WS-ID", MAINLINE_WS_ID],
        ["test-WS-ID"],
        None,
        True,
    ],
    *[
        [
            f"working case, mainline fallback with remove={remove}",
            "test-WS-ID",
            [rpcNotFound, mockState],
            "testMainlineReturnVal",
            [mockConfig],
            remove,
            "testMainlineReturnVal",
            None,
            None,
            ["test-WS-ID", MAINLINE_WS_ID],
            ["test-WS-ID"],
            None,
            True,
        ]
        for remove in (False, None)
    ],
    [
        "Deleted in WS",
        "test-WS-ID",
        [rpcNotFound, mockState],
        "testMainlineReturnVal",
        [mockConfig],
        True,
        None,
        StudioNotFoundException,
        None,
        ["test-WS-ID", MAINLINE_WS_ID],
        ["test-WS-ID"],
        "removed in workspace test-WS-ID",
        True,
    ],
    [
        "working case, in WS",
        "test-WS-ID",
        [mockState, None],
        "testReturnVal",
        [None],
        False,
        "testReturnVal",
        None,
        None,
        ["test-WS-ID"],
        [],
        None,
        False,
    ],
]


@pytest.mark.parametrize('case', studioCases, ids=[case[0] for case in studioCases])
def test_get_studio(case):
    (
        name,
        workspaceId,
        stateReturn,
        stateVal,
        confReturn,
        confRemove,
        expectedReturn,
        expectedException,
        expectedErrorCode,
        expectedStateWorkspaceIDs,
        expectedConfigWorkspaceIDs,
        expectedNotFoundDetails,
        expectSyncLookup,
    ) = case
    clientGetter = MagicMock()
    stateClient = MagicMock()
    configClient = MagicMock()
    stateWorkspaceIDs = []
    stateTimes = []
    configWorkspaceIDs = []
    stateResponses = iter(stateReturn)
    configResponses = iter(confReturn)
    syncTime = Timestamp(seconds=1735689600, nanos=123456789)

    def stateGetOne(req, timeout):
        assert req.key.studio_id.value == "test-studio-ID", name
        stateWorkspaceIDs.append(req.key.workspace_id.value)
        stateTimes.append(Timestamp(seconds=req.time.seconds, nanos=req.time.nanos))
        response = next(stateResponses)
        if isinstance(response, RpcError):
            raise response
        return response

    def configGetOne(req, timeout):
        assert req.key.studio_id.value == "test-studio-ID", name
        configWorkspaceIDs.append(req.key.workspace_id.value)
        response = next(configResponses)
        if isinstance(response, RpcError):
            raise response
        if response is mockConfig:
            config = models.StudioConfig()
            if confRemove is not None:
                config.remove.value = confRemove
            return services.StudioConfigResponse(value=config)
        return response

    stateClient.GetOne = MagicMock(side_effect=stateGetOne)
    configClient.GetOne = MagicMock(side_effect=configGetOne)
    clientGetter.side_effect = [stateClient, configClient]
    type(mockState).value = PropertyMock(return_value=stateVal)

    with patch(
        'cloudvision.cvlib.studio.getWorkspaceLastSynced',
        return_value=syncTime,
    ) as getLastSynced:
        if expectedException:
            with pytest.raises(expectedException) as excInfo:
                getStudio(clientGetter, "test-studio-ID", workspaceId)

            if expectedErrorCode is not None:
                error = excInfo.value.__cause__ or excInfo.value
                assert error.code() == expectedErrorCode
            if expectedNotFoundDetails is not None:
                assert str(excInfo.value) == (
                    f"Studio test-studio-ID not found. Details: "
                    f"{expectedNotFoundDetails}")
        else:
            result = getStudio(clientGetter, "test-studio-ID", workspaceId)
            assert result == expectedReturn, name

    assert stateWorkspaceIDs == expectedStateWorkspaceIDs, name
    assert stateTimes == [Timestamp()] + [syncTime] * (len(expectedStateWorkspaceIDs) - 1), name
    assert configWorkspaceIDs == expectedConfigWorkspaceIDs, name
    expectedStubs = [services.StudioServiceStub]
    if expectedConfigWorkspaceIDs:
        expectedStubs.append(services.StudioConfigServiceStub)
    assert [call.args[0] for call in clientGetter.call_args_list] == expectedStubs, name
    if expectSyncLookup:
        getLastSynced.assert_called_once_with(clientGetter, workspaceId)
    else:
        getLastSynced.assert_not_called()
