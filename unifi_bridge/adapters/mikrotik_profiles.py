"""Complete MikroTik RouterOS-only Ethernet Routers & Switches hardware catalog (excludes SwOS-only CSS*)."""

from __future__ import annotations

from dataclasses import dataclass

from unifi_bridge.adapters.base import DeviceRole
from unifi_bridge.adapters.omada_profiles import OmadaSwitchProfile, SwitchPortSpec


@dataclass(frozen=True)
class MikrotikProfileEntry:
    board_key: str
    role: DeviceRole
    profile: OmadaSwitchProfile


def _mt_ports(*groups: tuple[int, str, str, int, bool, str]) -> tuple[SwitchPortSpec, ...]:
    """Build port specs with MikroTik-authentic interface labels."""
    result: list[SwitchPortSpec] = []
    idx = 1
    for count, prefix, media, speed_mbps, poe_capable, poe_std in groups:
        for n in range(1, count + 1):
            label = f"{prefix}{n}" if count > 1 or prefix.endswith(("ether", "sfp-sfpplus", "qsfp", "combo")) else prefix
            result.append(
                SwitchPortSpec(
                    port_idx=idx,
                    label=label,
                    media=media,
                    max_speed_mbps=speed_mbps,
                    poe_capable=poe_capable,
                    poe_standard=poe_std,
                )
            )
            idx += 1
    return tuple(result)


def _entry(
    key: str,
    display_name: str,
    role: DeviceRole,
    unifi_model: str,
    poe_budget_w: float,
    series: str,
    ports: tuple[SwitchPortSpec, ...],
) -> MikrotikProfileEntry:
    return MikrotikProfileEntry(
        board_key=key,
        role=role,
        profile=OmadaSwitchProfile(
            model_key=key,
            display_name=display_name,
            unifi_model=unifi_model,
            total_ports=len(ports),
            poe_budget_w=poe_budget_w,
            ports=ports,
            vendor="mikrotik",
            series=series,
        ),
    )


_SW_SERIES = "MikroTik RouterOS Switches (CRS / netPower)"
_RT_SERIES = "MikroTik RouterOS Ethernet Routers (CCR / RB / hEX / L009)"
_AP_SERIES = "MikroTik RouterOS Wireless & Indoor APs (cAP / wAP / hAP / Audience)"
_LTE_SERIES = "MikroTik RouterOS LTE / 5G Gateways (Chateau / ATL / LHG / SXT / LtAP)"

MIKROTIK_CATALOG: dict[str, MikrotikProfileEntry] = {
    # ==================================================================
    # A) MikroTik RouterOS Switches (CRS* & netPower* — NO SwOS CSS*)
    # ==================================================================
    "CRS304-4XG-IN": _entry(
        "CRS304-4XG-IN", "MikroTik CRS304-4XG-IN (4× 10G RJ45 + 1× 1G Mgmt)", DeviceRole.SWITCH, "USW-Flex-XG", 0.0, _SW_SERIES,
        _mt_ports((4, "ether", "10GE", 10000, False, "none"), (1, "ether5 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS305-1G-4S+": _entry(
        "CRS305-1G-4S+", "MikroTik CRS305-1G-4S+IN (1× GbE + 4× 10G SFP+)", DeviceRole.SWITCH, "USW-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS309-1G-8S+IN": _entry(
        "CRS309-1G-8S+IN", "MikroTik CRS309-1G-8S+IN (1× GbE + 8× 10G SFP+)", DeviceRole.SWITCH, "US16XG", 0.0, _SW_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (8, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS310-8G+2S+IN": _entry(
        "CRS310-8G+2S+IN", "MikroTik CRS310-8G+2S+IN (8× 2.5G + 2× 10G SFP+)", DeviceRole.SWITCH, "US8P150", 0.0, _SW_SERIES,
        _mt_ports((8, "ether", "2.5GE", 2500, False, "none"), (2, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS310-1G-5S-4S+IN": _entry(
        "CRS310-1G-5S-4S+IN", "MikroTik CRS310-1G-5S-4S+IN (1× GbE + 5× SFP + 4× 10G SFP+)", DeviceRole.SWITCH, "US16XG", 0.0, _SW_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (5, "sfp", "SFP", 1000, False, "none"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS312-4C+8XG-RM": _entry(
        "CRS312-4C+8XG-RM", "MikroTik CRS312-4C+8XG-RM (8× 10G RJ45 + 4× 10G Combo + 1× 1G Mgmt)", DeviceRole.SWITCH, "US16XG", 0.0, _SW_SERIES,
        _mt_ports((8, "ether", "10GE", 10000, False, "none"), (4, "combo", "SFP+", 10000, False, "none"), (1, "ether9 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS317-1G-16S+RM": _entry(
        "CRS317-1G-16S+RM", "MikroTik CRS317-1G-16S+RM (1× GbE + 16× 10G SFP+)", DeviceRole.SWITCH, "USW-Pro-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (16, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS318-16P-2S+OUT": _entry(
        "CRS318-16P-2S+OUT", "MikroTik netPower 16P / CRS318-16P-2S+OUT (16× GbE PoE+ + 2× 10G SFP+ · 316 W)", DeviceRole.SWITCH, "USW-Pro-Max-16-POE", 316.0, _SW_SERIES,
        _mt_ports((16, "ether", "GE", 1000, True, "802.3af/at"), (2, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS320-8P-8B-4S+RM": _entry(
        "CRS320-8P-8B-4S+RM", "MikroTik CRS320-8P-8B-4S+RM (8× PoE+ + 8× PoE++ + 4× 10G SFP+ · 600 W)", DeviceRole.SWITCH, "USW-Pro-HD-24-POE", 600.0, _SW_SERIES,
        _mt_ports((8, "ether", "GE", 1000, True, "802.3af/at"), (8, "ether-bt", "GE", 1000, True, "802.3bt"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none"), (1, "ether17 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS326-24G-2S+RM": _entry(
        "CRS326-24G-2S+RM", "MikroTik CRS326-24G-2S+RM (24× GbE + 2× 10G SFP+)", DeviceRole.SWITCH, "USW-Pro-24", 0.0, _SW_SERIES,
        _mt_ports((24, "ether", "GE", 1000, False, "none"), (2, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS326-24S+2Q+RM": _entry(
        "CRS326-24S+2Q+RM", "MikroTik CRS326-24S+2Q+RM (24× 10G SFP+ + 2× 40G QSFP+ + 1× Mgmt)", DeviceRole.SWITCH, "USW-Pro-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((24, "sfp-sfpplus", "SFP+", 10000, False, "none"), (2, "qsfpplus", "QSFP+", 40000, False, "none"), (1, "ether1 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS328-24P-4S+RM": _entry(
        "CRS328-24P-4S+RM", "MikroTik CRS328-24P-4S+RM (24× GbE PoE+ + 4× 10G SFP+ · 450 W)", DeviceRole.SWITCH, "USW-Pro-HD-24-POE", 450.0, _SW_SERIES,
        _mt_ports((24, "ether", "GE", 1000, True, "802.3af/at"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS328-4C-20S-4S+RM": _entry(
        "CRS328-4C-20S-4S+RM", "MikroTik CRS328-4C-20S-4S+RM (4× Combo + 20× SFP + 4× 10G SFP+)", DeviceRole.SWITCH, "USW-Pro-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((4, "combo", "SFP", 1000, False, "none"), (20, "sfp", "SFP", 1000, False, "none"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS354-48G-4S+2Q+RM": _entry(
        "CRS354-48G-4S+2Q+RM", "MikroTik CRS354-48G-4S+2Q+RM (48× GbE + 4× 10G SFP+ + 2× 40G QSFP+)", DeviceRole.SWITCH, "USW-Pro-48", 0.0, _SW_SERIES,
        _mt_ports((48, "ether", "GE", 1000, False, "none"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none"), (2, "qsfpplus", "QSFP+", 40000, False, "none"), (1, "ether49 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS354-48P-4S+2Q+RM": _entry(
        "CRS354-48P-4S+2Q+RM", "MikroTik CRS354-48P-4S+2Q+RM (48× GbE PoE+ + 4× 10G SFP+ + 2× 40G QSFP+ · 700 W)", DeviceRole.SWITCH, "USW-Pro-48-POE", 700.0, _SW_SERIES,
        _mt_ports((48, "ether", "GE", 1000, True, "802.3af/at"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none"), (2, "qsfpplus", "QSFP+", 40000, False, "none"), (1, "ether49 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS418-8P-8G-2S+RM": _entry(
        "CRS418-8P-8G-2S+RM", "MikroTik CRS418-8P-8G-2S+RM (8× GbE PoE+ + 8× GbE + 2× 10G SFP+ · 150 W)", DeviceRole.SWITCH, "USW-16-POE", 150.0, _SW_SERIES,
        _mt_ports((8, "ether", "GE", 1000, True, "802.3af/at"), (8, "ether-np", "GE", 1000, False, "none"), (2, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CRS504-4XQ-IN": _entry(
        "CRS504-4XQ-IN", "MikroTik CRS504-4XQ-IN (4× 100G QSFP28 + 1× Mgmt)", DeviceRole.SWITCH, "USW-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((4, "qsfp28-", "QSFP28", 100000, False, "none"), (1, "ether1 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS510-8XS-2XQ-IN": _entry(
        "CRS510-8XS-2XQ-IN", "MikroTik CRS510-8XS-2XQ-IN (8× 25G SFP28 + 2× 100G QSFP28 + 1× Mgmt)", DeviceRole.SWITCH, "US16XG", 0.0, _SW_SERIES,
        _mt_ports((8, "sfp28-", "SFP28", 25000, False, "none"), (2, "qsfp28-", "QSFP28", 100000, False, "none"), (1, "ether1 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS518-16XS-2XQ-RM": _entry(
        "CRS518-16XS-2XQ-RM", "MikroTik CRS518-16XS-2XQ-RM (16× 25G SFP28 + 2× 100G QSFP28 + 1× Mgmt)", DeviceRole.SWITCH, "USW-Pro-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((16, "sfp28-", "SFP28", 25000, False, "none"), (2, "qsfp28-", "QSFP28", 100000, False, "none"), (1, "ether1 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CRS520-4XS-16XQ-RM": _entry(
        "CRS520-4XS-16XQ-RM", "MikroTik CRS520-4XS-16XQ-RM (4× 25G SFP28 + 16× 100G QSFP28 + 1× Mgmt)", DeviceRole.SWITCH, "USW-Pro-Aggregation", 0.0, _SW_SERIES,
        _mt_ports((4, "sfp28-", "SFP28", 25000, False, "none"), (16, "qsfp28-", "QSFP28", 100000, False, "none"), (1, "ether1 (Mgmt)", "GE", 1000, False, "none")),
    ),

    # ==================================================================
    # B) MikroTik RouterOS Ethernet Routers (CCR* / RB* / L009* / hEX*)
    # ==================================================================
    "CCR2216-1G-12XS-2XQ": _entry(
        "CCR2216-1G-12XS-2XQ", "MikroTik CCR2216-1G-12XS-2XQ (1× GbE + 12× 25G SFP28 + 2× 100G QSFP28)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (12, "sfp28-", "SFP28", 25000, False, "none"), (2, "qsfp28-", "QSFP28", 100000, False, "none")),
    ),
    "CCR2116-12G-4S+": _entry(
        "CCR2116-12G-4S+", "MikroTik CCR2116-12G-4S+ (12× GbE + 4× 10G SFP+ + 1× Mgmt)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((12, "ether", "GE", 1000, False, "none"), (4, "sfp-sfpplus", "SFP+", 10000, False, "none"), (1, "ether13 (Mgmt)", "GE", 1000, False, "none")),
    ),
    "CCR2004-16G-2S+": _entry(
        "CCR2004-16G-2S+", "MikroTik CCR2004-16G-2S+ (16× GbE + 2× 10G SFP+)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((16, "ether", "GE", 1000, False, "none"), (2, "sfp-sfpplus", "SFP+", 10000, False, "none")),
    ),
    "CCR2004-1G-12S+2XS": _entry(
        "CCR2004-1G-12S+2XS", "MikroTik CCR2004-1G-12S+2XS (1× GbE + 12× 10G SFP+ + 2× 25G SFP28)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (12, "sfp-sfpplus", "SFP+", 10000, False, "none"), (2, "sfp28-", "SFP28", 25000, False, "none")),
    ),
    "CCR2004-1G-2XS-PCIe": _entry(
        "CCR2004-1G-2XS-PCIe", "MikroTik CCR2004-1G-2XS-PCIe (1× GbE + 2× 25G SFP28)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (2, "sfp28-", "SFP28", 25000, False, "none")),
    ),
    "RB5009UPr+S+IN": _entry(
        "RB5009UPr+S+IN", "MikroTik RB5009UPr+S+IN (1× 2.5G PoE+ + 7× GbE PoE+ + 1× 10G SFP+ · 130 W)", DeviceRole.GATEWAY, "UXGPRO", 130.0, _RT_SERIES,
        _mt_ports((1, "ether1 (2.5G)", "2.5GE", 2500, True, "802.3af/at"), (7, "ether", "GE", 1000, True, "802.3af/at"), (1, "sfp-sfpplus1", "SFP+", 10000, False, "none")),
    ),
    "RB5009UG+S+IN": _entry(
        "RB5009UG+S+IN", "MikroTik RB5009UG+S+IN (1× 2.5G + 7× GbE + 1× 10G SFP+)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((1, "ether1 (2.5G)", "2.5GE", 2500, False, "none"), (7, "ether", "GE", 1000, False, "none"), (1, "sfp-sfpplus1", "SFP+", 10000, False, "none")),
    ),
    "RB4011iGS+RM": _entry(
        "RB4011iGS+RM", "MikroTik RB4011iGS+RM (10× GbE + 1× 10G SFP+)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _RT_SERIES,
        _mt_ports((10, "ether", "GE", 1000, False, "none"), (1, "sfp-sfpplus1", "SFP+", 10000, False, "none")),
    ),
    "RB3011UiAS-RM": _entry(
        "RB3011UiAS-RM", "MikroTik RB3011UiAS-RM (10× GbE + 1× SFP)", DeviceRole.GATEWAY, "UGW4", 0.0, _RT_SERIES,
        _mt_ports((10, "ether", "GE", 1000, False, "none"), (1, "sfp1", "SFP", 1000, False, "none")),
    ),
    "L009UiGS-RM": _entry(
        "L009UiGS-RM", "MikroTik L009UiGS-RM (8× GbE + 1× 2.5G SFP)", DeviceRole.GATEWAY, "UGW4", 0.0, _RT_SERIES,
        _mt_ports((8, "ether", "GE", 1000, False, "none"), (1, "sfp1", "SFP", 2500, False, "none")),
    ),
    "RB760iGS": _entry(
        "RB760iGS", "MikroTik hEX S / RB760iGS (5× GbE + 1× SFP)", DeviceRole.GATEWAY, "UGW3", 0.0, _RT_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none"), (1, "sfp1", "SFP", 1000, False, "none")),
    ),
    "RB750Gr3": _entry(
        "RB750Gr3", "MikroTik hEX / RB750Gr3 / E50UG (5× GbE)", DeviceRole.GATEWAY, "UGW3", 0.0, _RT_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none")),
    ),
    "RB960PGS": _entry(
        "RB960PGS", "MikroTik hEX PoE / RB960PGS (5× GbE · 4× PoE Out + 1× SFP)", DeviceRole.GATEWAY, "UGW3", 48.0, _RT_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (4, "ether", "GE", 1000, True, "802.3af/at"), (1, "sfp1", "SFP", 1000, False, "none")),
    ),
    "RB960PGS-PB": _entry(
        "RB960PGS-PB", "MikroTik PowerBox Pro / RB960PGS-PB (5× GbE · 4× PoE Out + 1× SFP)", DeviceRole.GATEWAY, "UGW3", 48.0, _RT_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none"), (4, "ether", "GE", 1000, True, "802.3af/at"), (1, "sfp1", "SFP", 1000, False, "none")),
    ),

    # ==================================================================
    # C) MikroTik RouterOS Wireless & Indoor APs (cAP / wAP / hAP / Audience)
    # ==================================================================
    "cAPGi-5HaxD2HaxD": _entry(
        "cAPGi-5HaxD2HaxD", "MikroTik cAP ax (Wi-Fi 6 Ceiling AP · 2× GbE)", DeviceRole.AP, "U6-Pro", 0.0, _AP_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "RBcAPGi-5acD2nD-XL": _entry(
        "RBcAPGi-5acD2nD-XL", "MikroTik cAP XL ac (Wi-Fi 5 High-Gain Ceiling AP · 2× GbE)", DeviceRole.AP, "UAP-AC-LR", 0.0, _AP_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "RBcAPGi-5acD2nD": _entry(
        "RBcAPGi-5acD2nD", "MikroTik cAP ac (Wi-Fi 5 Ceiling AP · 2× GbE)", DeviceRole.AP, "UAP-AC-LITE", 0.0, _AP_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "wAPG-5HaxD2HaxD": _entry(
        "wAPG-5HaxD2HaxD", "MikroTik wAP ax (Wi-Fi 6 Indoor/Outdoor AP · 2× GbE)", DeviceRole.AP, "U6-Mesh", 0.0, _AP_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "RBwAPG-5HacD2HnD": _entry(
        "RBwAPG-5HacD2HnD", "MikroTik wAP ac (Wi-Fi 5 Indoor/Outdoor AP · 2× GbE)", DeviceRole.AP, "UAP-AC-M", 0.0, _AP_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "C53UiG+5HPaxD2HPaxD": _entry(
        "C53UiG+5HPaxD2HPaxD", "MikroTik hAP ax3 (Wi-Fi 6 · 1× 2.5G + 4× GbE)", DeviceRole.AP, "U6-Enterprise", 0.0, _AP_SERIES,
        _mt_ports((1, "ether1 (2.5G)", "2.5GE", 2500, False, "none"), (4, "ether", "GE", 1000, False, "none")),
    ),
    "C52iG-5HaxD2HaxD-TC": _entry(
        "C52iG-5HaxD2HaxD-TC", "MikroTik hAP ax2 (Wi-Fi 6 · 5× GbE)", DeviceRole.AP, "U6-Pro", 0.0, _AP_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none")),
    ),
    "L41G-2axD": _entry(
        "L41G-2axD", "MikroTik hAP ax lite (Wi-Fi 6 2.4 GHz · 4× GbE)", DeviceRole.AP, "U6-Lite", 0.0, _AP_SERIES,
        _mt_ports((4, "ether", "GE", 1000, False, "none")),
    ),
    "RBD53iG-5HacD2HnD": _entry(
        "RBD53iG-5HacD2HnD", "MikroTik hAP ac3 (Wi-Fi 5 · 5× GbE)", DeviceRole.AP, "UAP-AC-PRO", 0.0, _AP_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none")),
    ),
    "RBD52G-5HacD2HnD-TC": _entry(
        "RBD52G-5HacD2HnD-TC", "MikroTik hAP ac2 (Wi-Fi 5 · 5× GbE)", DeviceRole.AP, "UAP-AC-LITE", 0.0, _AP_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none")),
    ),
    "RBD25G-5HPacQD2HPnD": _entry(
        "RBD25G-5HPacQD2HPnD", "MikroTik Audience (Tri-Band Mesh AP · 2× GbE)", DeviceRole.AP, "UAP-AC-HD", 0.0, _AP_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "H53UiG-5HaxQ2HaxQ": _entry(
        "H53UiG-5HaxQ2HaxQ", "MikroTik Chateau PRO ax (AX3600 4×4 Wi-Fi 6 · 5× GbE)", DeviceRole.AP, "U6-Enterprise", 0.0, _AP_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none")),
    ),

    # ==================================================================
    # D) MikroTik RouterOS LTE / 5G Gateways & CPEs
    # ==================================================================
    "Chateau 5G ax": _entry(
        "Chateau 5G ax", "MikroTik Chateau 5G ax (5G · Wi-Fi 6 · 1× 2.5G + 4× GbE)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _LTE_SERIES,
        _mt_ports((1, "ether1 (2.5G)", "2.5GE", 2500, False, "none"), (4, "ether", "GE", 1000, False, "none")),
    ),
    "Chateau LTE18 ax": _entry(
        "Chateau LTE18 ax", "MikroTik Chateau LTE18 ax (LTE Cat18 · Wi-Fi 6 · 1× 2.5G + 4× GbE)", DeviceRole.GATEWAY, "UXGPRO", 0.0, _LTE_SERIES,
        _mt_ports((1, "ether1 (2.5G)", "2.5GE", 2500, False, "none"), (4, "ether", "GE", 1000, False, "none")),
    ),
    "Chateau LTE12": _entry(
        "Chateau LTE12", "MikroTik Chateau LTE12 / LTE6 (LTE · Wi-Fi 5 · 5× GbE)", DeviceRole.GATEWAY, "UGW3", 0.0, _LTE_SERIES,
        _mt_ports((5, "ether", "GE", 1000, False, "none")),
    ),
    "ATL 5G R16": _entry(
        "ATL 5G R16", "MikroTik ATL 5G R16 (Outdoor 5G Directional CPE · 1× GbE)", DeviceRole.GATEWAY, "UGW3", 0.0, _LTE_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none")),
    ),
    "LHG LTE18": _entry(
        "LHG LTE18", "MikroTik LHG LTE18 / LTE6 (Outdoor Grid LTE CPE · 1× GbE)", DeviceRole.GATEWAY, "UGW3", 0.0, _LTE_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none")),
    ),
    "SXT LTE6": _entry(
        "SXT LTE6", "MikroTik SXT LTE6 (Outdoor Panel LTE CPE · 2× Ethernet)", DeviceRole.GATEWAY, "UGW3", 0.0, _LTE_SERIES,
        _mt_ports((2, "ether", "GE", 1000, False, "none")),
    ),
    "LtAP LTE6": _entry(
        "LtAP LTE6", "MikroTik LtAP LTE6 / mini (Mobile LTE + GPS + Wi-Fi)", DeviceRole.GATEWAY, "UGW3", 0.0, _LTE_SERIES,
        _mt_ports((1, "ether1", "GE", 1000, False, "none")),
    ),
}

# Aliases for common MikroTik board-name variants (RouterOS /rest/system/resource -> board-name)
_BOARD_ALIASES: dict[str, str] = {
    "CRS305-1G-4S+IN": "CRS305-1G-4S+",
    "NETPOWER 16P": "CRS318-16P-2S+OUT",
    "RB5009UPR+S+OUT": "RB5009UPr+S+IN",
    "E50UG": "RB750Gr3",
    "HEX S": "RB760iGS",
    "HEX POE": "RB960PGS",
    "HEX": "RB750Gr3",
    "POWERBOX PRO": "RB960PGS-PB",
    "CAP AX": "cAPGi-5HaxD2HaxD",
    "CAP XL AC": "RBcAPGi-5acD2nD-XL",
    "CAP AC": "RBcAPGi-5acD2nD",
    "WAP AX": "wAPG-5HaxD2HaxD",
    "WAP AC": "RBwAPG-5HacD2HnD",
    "HAP AX3": "C53UiG+5HPaxD2HPaxD",
    "HAP AX2": "C52iG-5HaxD2HaxD-TC",
    "HAP AX LITE": "L41G-2axD",
    "HAP AC3": "RBD53iG-5HacD2HnD",
    "HAP AC2": "RBD52G-5HacD2HnD-TC",
    "AUDIENCE": "RBD25G-5HPacQD2HPnD",
    "CHATEAU PRO AX": "H53UiG-5HaxQ2HaxQ",
    "S53UG+5HAXD2HAXD-TC&RG502Q": "Chateau 5G ax",
    "S53UG+5HAXD2HAXD-TC&EG18": "Chateau LTE18 ax",
    "CHATEAU LTE6": "Chateau LTE12",
    "ATLGM": "ATL 5G R16",
    "RBLHGR": "LHG LTE18",
    "RBSXTR": "SXT LTE6",
    "RBLTAP": "LtAP LTE6",
}

_SORTED_MIKROTIK_MATCHERS: tuple[tuple[str, MikrotikProfileEntry], ...] = tuple(
    sorted(
        [
            *((k.upper().replace(" ", ""), v) for k, v in MIKROTIK_CATALOG.items()),
            *((alias.upper().replace(" ", ""), MIKROTIK_CATALOG[target]) for alias, target in _BOARD_ALIASES.items()),
        ],
        key=lambda item: len(item[0]),
        reverse=True,
    )
)


def match_mikrotik_profile(board_name: str | None) -> MikrotikProfileEntry | None:
    """Match a RouterOS board-name (longest-first) to its RouterOS-only profile."""
    if not board_name:
        return None
    norm = board_name.upper().replace(" ", "")
    for key, entry in _SORTED_MIKROTIK_MATCHERS:
        if key in norm:
            return entry
    return None
