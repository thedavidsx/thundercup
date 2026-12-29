"""Dónde abre la ventana: 1440 × 960 si cabe, ajustada y maximizada si no, siempre a la vista."""

import pytest
from PySide6.QtCore import QRect

from videoscriptio.presentation.views.window_placement import FRAME_HEIGHT, Placement, place

FULL_HD = QRect(0, 0, 1920, 1040)  # sin la barra de tareas
LAPTOP = QRect(0, 0, 1366, 728)  # 1366 × 768 sin la barra de tareas


def inside(placement: Placement, area: QRect) -> bool:
    frame = QRect(placement.x, placement.y, placement.width, placement.height + FRAME_HEIGHT)
    return area.contains(frame)


def test_a_big_enough_screen_opens_at_1440_by_960_centered_and_not_maximized():
    placement = place(None, [FULL_HD])
    assert (placement.width, placement.height, placement.maximized) == (1440, 960, False)
    assert (placement.x, placement.y) == (240, 16)
    assert inside(placement, FULL_HD)


def test_a_1366_by_768_screen_opens_complete_visible_and_maximized():
    placement = place(None, [LAPTOP])
    assert placement.maximized
    assert inside(placement, LAPTOP)
    assert placement.width <= 1366 and placement.height + FRAME_HEIGHT <= 728


@pytest.mark.parametrize(
    "area", [QRect(0, 0, 1280, 672), QRect(0, 0, 800, 560), QRect(0, 0, 1536, 816)]
)
def test_any_smaller_screen_gets_the_window_fitted_to_it(area):
    placement = place(None, [area])
    assert placement.maximized and inside(placement, area)


def test_a_remembered_size_and_position_are_respected_if_they_are_in_view():
    saved = Placement(100, 50, 1000, 700)
    assert place(saved, [FULL_HD]) == saved


def test_a_remembered_maximized_state_is_kept():
    placement = place(Placement(100, 50, 1000, 700, maximized=True), [FULL_HD])
    assert placement.maximized and (placement.width, placement.height) == (1000, 700)


def test_a_position_on_a_screen_that_is_gone_comes_back_to_the_main_one():
    saved = Placement(2500, 100, 1000, 700)  # estaba en un segundo monitor
    placement = place(saved, [FULL_HD])
    assert inside(placement, FULL_HD) and (placement.width, placement.height) == (1000, 700)
    assert placement.x == 460  # centrada


@pytest.mark.parametrize(
    "saved", [Placement(-3000, -3000, 1000, 700), Placement(1900, 1000, 1000, 700)]
)
def test_a_position_out_of_view_is_never_kept(saved):
    assert inside(place(saved, [FULL_HD]), FULL_HD)


def test_a_remembered_size_bigger_than_a_smaller_screen_is_fitted_and_maximized():
    placement = place(Placement(0, 0, 1800, 1000), [LAPTOP])
    assert placement.maximized and inside(placement, LAPTOP)


def test_a_remembered_position_on_the_second_screen_stays_there_if_it_exists():
    second = QRect(1920, 0, 1600, 860)
    saved = Placement(2000, 40, 1200, 700)
    assert place(saved, [FULL_HD, second]) == saved


def test_the_remembered_position_is_pulled_inside_the_screen_when_it_hangs_over_the_edge():
    placement = place(Placement(1000, 600, 1200, 700), [FULL_HD])
    assert inside(placement, FULL_HD)


def test_encode_and_decode_round_trip():
    saved = Placement(-20, 30, 1280, 800, maximized=True)
    assert Placement.decode(saved.encode()) == saved


@pytest.mark.parametrize(
    "text",
    ["", "1,2,3", "a,b,c,d,e", "0,0,100,100,0", "0,0,1000,700,2", "0,0,99999,700,0",
     "999999,0,1000,700,0", "0,0,1000,700,0,1", "0,0,1000.5,700,0", "0,0,1000,-700,0",
     "\x00,0,1000,700,0"],
)  # fmt: skip
def test_what_cannot_be_read_back_is_discarded(text):
    assert Placement.decode(text) is None
