from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.ride_service import RideNotFoundError, RideService


@pytest.mark.asyncio
async def test_preview_uses_only_the_invite_rpc():
    client = MagicMock()
    execute = AsyncMock(return_value=MagicMock(data=[{"name": "Coast"}]))
    client.rpc.return_value.execute = execute
    with patch("app.services.ride_service.get_supabase", AsyncMock(return_value=client)):
        assert await RideService().preview_invite(" abcdef ") == "Coast"
        client.rpc.assert_called_once_with("preview_invite", {"p_code": "ABCDEF"})
        client.table.assert_not_called()
        execute.return_value.data = []
        for code in ["ABCDEF", "BAD"]:
            with pytest.raises(RideNotFoundError):
                await RideService().preview_invite(code)
        assert execute.await_count == 2
