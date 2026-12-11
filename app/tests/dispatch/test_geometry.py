from dispatch.services.geometry import great_circle_nm


def test_sbsp_sbkp_distance() -> None:
    distance = great_circle_nm(-23.6266, -46.6554, -23.0074, -47.1345)
    assert 40 < distance < 50


def test_sbrj_sbsp_distance() -> None:
    distance = great_circle_nm(-22.9105, -43.1631, -23.6266, -46.6554)
    assert 180 < distance < 200


def test_zero_distance() -> None:
    assert great_circle_nm(-23.6, -46.6, -23.6, -46.6) == 0
