"""Tests for TP-Link Omada hardware profiles (TL-SG2210P, TL-SG2008P, EAP660/620 HD, EAP610) and PoE validation."""

from __future__ import annotations

from unifi_bridge.adapters.omada_profiles import (
    SWITCH_PROFILES,
    match_ap_profile,
    match_switch_profile,
    validate_port_plan,
)


def test_hardware_profile_matching() -> None:
    sg2210 = match_switch_profile("TL-SG2210P v3.20")
    assert sg2210 is not None
    assert sg2210.unifi_model == "US8P150"
    assert sg2210.total_ports == 10
    assert sg2210.ports[8].media == "SFP" and sg2210.ports[8].poe_capable is False

    sg2008 = match_switch_profile("TL-SG2008P v2.0")
    assert sg2008 is not None
    assert sg2008.unifi_model == "US8P60"
    assert sg2008.ports[3].poe_capable is True
    assert sg2008.ports[4].poe_capable is False

    sg3428 = match_switch_profile("SG3428MP v6.0")
    assert sg3428 is not None
    assert match_switch_profile("TL-SG3428MP v4.0") == sg3428
    assert sg3428.unifi_model == "USW-Pro-HD-24-POE"
    assert sg3428.total_ports == 28
    assert sg3428.poe_budget_w == 384.0
    assert sg3428.ports[23].poe_capable is True
    assert sg3428.ports[24].media == "SFP" and sg3428.ports[24].poe_capable is False

    sg3210 = match_switch_profile("TL-SG3210 v3.0")
    assert sg3210 is not None
    assert match_switch_profile("SG3210 v4.0") == sg3210
    assert sg3210.total_ports == 10
    assert sg3210.poe_budget_w == 0.0
    assert all(not p.poe_capable for p in sg3210.ports)
    assert sg3210.ports[8].media == "SFP" and sg3210.ports[9].media == "SFP"

    crs326 = match_switch_profile("CRS326-24G-2S+RM")
    assert crs326 is not None
    assert crs326.unifi_model == "USW-Pro-24"
    assert crs326.total_ports == 26
    assert crs326.poe_budget_w == 0.0
    assert crs326.ports[24].media == "SFP+" and crs326.ports[24].max_speed_mbps == 10000

    crs317 = match_switch_profile("CRS317-1G-16S+RM")
    assert crs317 is not None
    assert crs317.unifi_model == "USW-Pro-Aggregation"
    assert crs317.total_ports == 17
    assert crs317.ports[0].label == "ether1" and crs317.ports[0].media == "GE"
    assert crs317.ports[16].label == "sfp-sfpplus16" and crs317.ports[16].media == "SFP+"

    crs312 = match_switch_profile("CRS312-4C+8XG-RM")
    assert crs312 is not None
    assert crs312.unifi_model == "US16XG"
    assert crs312.total_ports == 13
    assert crs312.ports[0].media == "10GE" and crs312.ports[8].label == "combo1"

    crs305 = match_switch_profile("CRS305-1G-4S+IN")
    assert crs305 is not None
    assert crs305.unifi_model == "USW-Aggregation"
    assert crs305.total_ports == 5
    assert crs305.ports[4].label == "sfp-sfpplus4" and crs305.ports[4].media == "SFP+"

    # Full Omada lineup longest-match verification
    assert match_switch_profile("SG3428XPP-M2 v1.0").model_key == "SG3428XPP-M2"
    assert match_switch_profile("SG3428XMP v2.0").model_key == "SG3428XMP"
    assert match_switch_profile("SG3428X v1.20").model_key == "SG3428X"
    assert match_switch_profile("SG3428 v2.0").model_key == "SG3428"
    assert match_switch_profile("SX6632YF v1.0").total_ports == 32
    assert match_switch_profile("SX3206HPP v1.0").poe_budget_w == 200.0
    assert match_switch_profile("SG3210XHP-M2 v2.0").ports[0].max_speed_mbps == 2500
    assert match_switch_profile("ES228GMP v1.0").poe_budget_w == 384.0
    assert match_switch_profile("SG2005P-PD v1.0").unifi_model == "USW-Flex"
    assert len(SWITCH_PROFILES) >= 40

    # MikroTik RouterOS-only catalog (zero SwOS CSS*)
    from unifi_bridge.adapters.mikrotik_profiles import MIKROTIK_CATALOG, match_mikrotik_profile

    assert len(MIKROTIK_CATALOG) == 53
    assert not any(k.startswith("CSS") for k in MIKROTIK_CATALOG)
    assert match_mikrotik_profile("CRS328-24P-4S+RM").profile.unifi_model == "USW-Pro-HD-24-POE"
    assert match_mikrotik_profile("CRS520-4XS-16XQ-RM").profile.unifi_model == "USW-Pro-Aggregation"
    assert match_mikrotik_profile("CCR2216-1G-12XS-2XQ").role.value == "gateway"
    assert match_mikrotik_profile("RB5009UPr+S+IN").profile.poe_budget_w == 130.0
    assert match_mikrotik_profile("L009UiGS-RM").profile.unifi_model == "UGW4"
    assert match_mikrotik_profile("CSS326-24G-2S+RM") is None
    # MikroTik Wireless & LTE/5G
    assert match_mikrotik_profile("cAPGi-5HaxD2HaxD").profile.unifi_model == "U6-Pro"
    assert match_mikrotik_profile("hAP ax3").profile.unifi_model == "U6-Enterprise"
    assert match_mikrotik_profile("Chateau 5G ax").role.value == "gateway"
    assert match_mikrotik_profile("ATL 5G R16").profile.unifi_model == "UGW3"
    # Omada Ceiling & Wall APs
    assert match_ap_profile("EAP783 v1.0").unifi_model == "U7-Pro-Max"
    assert match_ap_profile("EAP725-Wall v1.0").unifi_model == "U7-Pro-Wall"
    assert match_ap_profile("EAP655-Wall v1.0").unifi_model == "U6-IW"
    assert match_ap_profile("EAP615-WE v1.0").unifi_model == "U6-IW"

    eap660 = match_ap_profile("EAP660 HD(EU) v1.0")
    assert eap660 is not None
    assert eap660.unifi_model == "U6-Enterprise"
    assert eap660.uplink_speed_mbps == 2500

    assert match_ap_profile("EAP620 HD v3.0").unifi_model == "U6-Pro"
    assert match_ap_profile("EAP610 v2.0").unifi_model == "U6-Lite"
    eap773 = match_ap_profile("EAP773(EU) v1.0")
    assert eap773 is not None
    assert eap773.unifi_model == "U7-Pro-Max"
    assert eap773.uplink_speed_mbps == 10000
    assert eap773.max_power_w == 24.3


def test_poe_budget_and_non_poe_port_validation() -> None:
    sg2008 = SWITCH_PROFILES["TL-SG2008P"]

    # Valid plan: EAP660 HD (21.5W) + EAP620 HD (12.8W) + EAP610 (11.0W) = 45.3W <= 62W on PoE ports 1-3
    ok_res = validate_port_plan(
        sg2008,
        [
            {"port_idx": 1, "poe_enable": True, "preset": "EAP660 HD"},
            {"port_idx": 2, "poe_enable": True, "preset": "EAP620 HD"},
            {"port_idx": 3, "poe_enable": True, "preset": "EAP610"},
        ],
    )
    assert ok_res["valid"] is True
    assert ok_res["estimated_poe_w"] == 45.3
    # Warns that EAP660 HD is 2.5G on a 1G switch port
    assert any("2.5G" in w for w in ok_res["warnings"])

    # Invalid plan: PoE enabled on non-PoE port 5 of TL-SG2008P
    bad_res = validate_port_plan(
        sg2008,
        [{"port_idx": 5, "poe_enable": True, "preset": "EAP610"}],
    )
    assert bad_res["valid"] is False
    assert any("kein PoE" in e for e in bad_res["errors"])
