"""Hardware profiles & port-configuration templates for TP-Link Omada switches and EAPs."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SwitchPortSpec:
    port_idx: int
    label: str
    media: str  # "GE" | "SFP" | "SFP+"
    max_speed_mbps: int
    poe_capable: bool
    poe_standard: str  # "802.3af/at" | "none"


@dataclass(frozen=True)
class OmadaSwitchProfile:
    model_key: str
    display_name: str
    unifi_model: str
    total_ports: int
    poe_budget_w: float
    ports: tuple[SwitchPortSpec, ...]
    vendor: str = "omada"

    def to_dict(self) -> dict[str, object]:
        return {
            "model_key": self.model_key,
            "display_name": self.display_name,
            "vendor": self.vendor,
            "unifi_model": self.unifi_model,
            "total_ports": self.total_ports,
            "poe_budget_w": self.poe_budget_w,
            "ports": [asdict(p) for p in self.ports],
        }


@dataclass(frozen=True)
class OmadaApProfile:
    model_key: str
    display_name: str
    unifi_model: str
    uplink_speed_mbps: int
    poe_standard: str
    max_power_w: float
    wifi_standard: str
    recommended_note: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


# ----------------------------------------------------------------------
# Exact Hardware Catalog for User's TP-Link Omada Fleet
# ----------------------------------------------------------------------
SWITCH_PROFILES: dict[str, OmadaSwitchProfile] = {
    "TL-SG2210P": OmadaSwitchProfile(
        model_key="TL-SG2210P",
        display_name="TP-Link TL-SG2210P (8× GbE PoE+ + 2× SFP)",
        unifi_model="US8P150",
        total_ports=10,
        poe_budget_w=61.0,
        ports=(
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"Port {i}",
                    media="GE",
                    max_speed_mbps=1000,
                    poe_capable=True,
                    poe_standard="802.3af/at",
                )
                for i in range(1, 9)
            ),
            SwitchPortSpec(port_idx=9, label="SFP 9", media="SFP", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
            SwitchPortSpec(port_idx=10, label="SFP 10", media="SFP", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
        ),
    ),
    "TL-SG2008P": OmadaSwitchProfile(
        model_key="TL-SG2008P",
        display_name="TP-Link TL-SG2008P (4× GbE PoE+ + 4× GbE)",
        unifi_model="US8P60",
        total_ports=8,
        poe_budget_w=62.0,
        ports=(
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"Port {i}",
                    media="GE",
                    max_speed_mbps=1000,
                    poe_capable=True,
                    poe_standard="802.3af/at",
                )
                for i in range(1, 5)
            ),
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"Port {i}",
                    media="GE",
                    max_speed_mbps=1000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(5, 9)
            ),
        ),
    ),
    "SG3428MP": OmadaSwitchProfile(
        model_key="SG3428MP",
        display_name="TP-Link SG3428MP (24× GbE PoE+ + 4× SFP · 384 W)",
        unifi_model="USW-Pro-HD-24-POE",
        total_ports=28,
        poe_budget_w=384.0,
        ports=(
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"Port {i}",
                    media="GE",
                    max_speed_mbps=1000,
                    poe_capable=True,
                    poe_standard="802.3af/at",
                )
                for i in range(1, 25)
            ),
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"SFP {i}",
                    media="SFP",
                    max_speed_mbps=1000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(25, 29)
            ),
        ),
    ),
    "TL-SG3210": OmadaSwitchProfile(
        model_key="TL-SG3210",
        display_name="TP-Link TL-SG3210 (8× GbE + 2× SFP · Non-PoE)",
        unifi_model="US8P150",
        total_ports=10,
        poe_budget_w=0.0,
        ports=(
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"Port {i}",
                    media="GE",
                    max_speed_mbps=1000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(1, 9)
            ),
            SwitchPortSpec(port_idx=9, label="SFP 9", media="SFP", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
            SwitchPortSpec(port_idx=10, label="SFP 10", media="SFP", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
        ),
    ),
    "CRS326-24G-2S+RM": OmadaSwitchProfile(
        model_key="CRS326-24G-2S+RM",
        display_name="MikroTik CRS326-24G-2S+RM (24× GbE + 2× 10G SFP+ · Non-PoE)",
        unifi_model="USW-Pro-24",
        total_ports=26,
        poe_budget_w=0.0,
        vendor="mikrotik",
        ports=(
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"ether{i}",
                    media="GE",
                    max_speed_mbps=1000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(1, 25)
            ),
            SwitchPortSpec(port_idx=25, label="sfp-sfpplus1", media="SFP+", max_speed_mbps=10000, poe_capable=False, poe_standard="none"),
            SwitchPortSpec(port_idx=26, label="sfp-sfpplus2", media="SFP+", max_speed_mbps=10000, poe_capable=False, poe_standard="none"),
        ),
    ),
    "CRS317-1G-16S+RM": OmadaSwitchProfile(
        model_key="CRS317-1G-16S+RM",
        display_name="MikroTik CRS317-1G-16S+RM (1× GbE + 16× 10G SFP+ · Non-PoE)",
        unifi_model="USW-Pro-Aggregation",
        total_ports=17,
        poe_budget_w=0.0,
        vendor="mikrotik",
        ports=(
            SwitchPortSpec(port_idx=1, label="ether1", media="GE", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
            *(
                SwitchPortSpec(
                    port_idx=i + 1,
                    label=f"sfp-sfpplus{i}",
                    media="SFP+",
                    max_speed_mbps=10000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(1, 17)
            ),
        ),
    ),
    "CRS312-4C+8XG-RM": OmadaSwitchProfile(
        model_key="CRS312-4C+8XG-RM",
        display_name="MikroTik CRS312-4C+8XG-RM (8× 10G RJ45 + 4× 10G Combo + 1× 1G Mgmt)",
        unifi_model="US16XG",
        total_ports=13,
        poe_budget_w=0.0,
        vendor="mikrotik",
        ports=(
            *(
                SwitchPortSpec(
                    port_idx=i,
                    label=f"ether{i}",
                    media="10GE",
                    max_speed_mbps=10000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(1, 9)
            ),
            *(
                SwitchPortSpec(
                    port_idx=8 + i,
                    label=f"combo{i}",
                    media="SFP+",
                    max_speed_mbps=10000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(1, 5)
            ),
            SwitchPortSpec(port_idx=13, label="ether9 (Mgmt)", media="GE", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
        ),
    ),
    "CRS305-1G-4S+": OmadaSwitchProfile(
        model_key="CRS305-1G-4S+",
        display_name="MikroTik CRS305-1G-4S+IN (1× GbE + 4× 10G SFP+ · Non-PoE)",
        unifi_model="USW-Aggregation",
        total_ports=5,
        poe_budget_w=0.0,
        vendor="mikrotik",
        ports=(
            SwitchPortSpec(port_idx=1, label="ether1", media="GE", max_speed_mbps=1000, poe_capable=False, poe_standard="none"),
            *(
                SwitchPortSpec(
                    port_idx=i + 1,
                    label=f"sfp-sfpplus{i}",
                    media="SFP+",
                    max_speed_mbps=10000,
                    poe_capable=False,
                    poe_standard="none",
                )
                for i in range(1, 5)
            ),
        ),
    ),
}

AP_PROFILES: dict[str, OmadaApProfile] = {
    "EAP660 HD": OmadaApProfile(
        model_key="EAP660 HD",
        display_name="TP-Link EAP660 HD (AX3600 · 2.5G PoE+)",
        unifi_model="U6-Enterprise",
        uplink_speed_mbps=2500,
        poe_standard="802.3at (PoE+)",
        max_power_w=21.5,
        wifi_standard="Wi-Fi 6 (4×4 MU-MIMO)",
        recommended_note="Benötigt PoE+ (802.3at, bis 21.5 W). An GbE-Switch-Ports mit 1G-Link, für volle 2.5G an 2.5G-PoE+-Port.",
    ),
    "EAP620 HD": OmadaApProfile(
        model_key="EAP620 HD",
        display_name="TP-Link EAP620 HD (AX1800 · 1G PoE+)",
        unifi_model="U6-Pro",
        uplink_speed_mbps=1000,
        poe_standard="802.3at (PoE+)",
        max_power_w=12.8,
        wifi_standard="Wi-Fi 6 (2×2 MU-MIMO)",
        recommended_note="Ideal für PoE+-Ports 1–8 (SG2210P) oder 1–4 (SG2008P) als AP-Trunk (Management-VLAN untagged + SSID-VLANs tagged).",
    ),
    "EAP610": OmadaApProfile(
        model_key="EAP610",
        display_name="TP-Link EAP610 (AX1800 · 1G PoE+)",
        unifi_model="U6-Lite",
        uplink_speed_mbps=1000,
        poe_standard="802.3at (PoE+)",
        max_power_w=11.0,
        wifi_standard="Wi-Fi 6 (2×2 MU-MIMO)",
        recommended_note="Sparsamer Wi-Fi-6-AP (11 W max). Passt problemlos mehrfach ins 61 W / 62 W PoE-Budget.",
    ),
    "EAP773": OmadaApProfile(
        model_key="EAP773",
        display_name="TP-Link EAP773 (BE9300 Wi-Fi 7 · 10G · PoE++)",
        unifi_model="U7-Pro-Max",
        uplink_speed_mbps=10000,
        poe_standard="802.3bt (PoE++)",
        max_power_w=24.3,
        wifi_standard="Wi-Fi 7 Tri-Band (2.4 / 5 / 6 GHz)",
        recommended_note="10G-Port & PoE++ (802.3bt, 24.3 W max). Läuft auch an 802.3at PoE+ / 1G-Port, dort ggf. mit reduzierter 6-GHz-Leistung.",
    ),
}


def match_switch_profile(raw_model: str | None) -> OmadaSwitchProfile | None:
    if not raw_model:
        return None
    norm = raw_model.upper().replace(" ", "").replace("-", "")
    for key, profile in SWITCH_PROFILES.items():
        clean_key = key.replace("-", "").replace("TL", "")
        if clean_key in norm:
            return profile
    return None


def match_ap_profile(raw_model: str | None) -> OmadaApProfile | None:
    if not raw_model:
        return None
    norm = raw_model.upper().replace(" ", "")
    for key, profile in AP_PROFILES.items():
        if key.replace(" ", "") in norm:
            return profile
    return None


def validate_port_plan(
    profile: OmadaSwitchProfile,
    port_configs: list[dict[str, object]],
) -> dict[str, object]:
    """Validate PoE capability and total PoE budget for a switch port configuration plan."""
    spec_by_idx = {p.port_idx: p for p in profile.ports}
    errors: list[str] = []
    warnings: list[str] = []
    estimated_poe_w = 0.0

    for item in port_configs:
        idx = int(item.get("port_idx", 0))
        spec = spec_by_idx.get(idx)
        if spec is None:
            errors.append(f"Port {idx} existiert auf {profile.model_key} nicht (1–{profile.total_ports}).")
            continue

        poe_enabled = bool(item.get("poe_enable", False))
        preset = str(item.get("preset") or "")
        if poe_enabled and not spec.poe_capable:
            errors.append(
                f"{spec.label} auf {profile.model_key} unterstützt kein PoE (nur Ports mit 802.3af/at)."
            )
            continue

        if poe_enabled:
            ap_prof = match_ap_profile(preset)
            if ap_prof:
                estimated_poe_w += ap_prof.max_power_w
                if ap_prof.uplink_speed_mbps > spec.max_speed_mbps:
                    ap_gbps = ap_prof.uplink_speed_mbps / 1000
                    sw_gbps = spec.max_speed_mbps / 1000
                    warnings.append(
                        f"{spec.label}: {ap_prof.model_key} unterstützt {ap_gbps:g}G, {profile.model_key} liefert max. {sw_gbps:g}G (läuft stabil mit {sw_gbps:g}G)."
                    )
                if "802.3bt" in ap_prof.poe_standard and "802.3bt" not in spec.poe_standard:
                    warnings.append(
                        f"{spec.label}: {ap_prof.model_key} empfiehlt PoE++ (802.3bt, {ap_prof.max_power_w} W) — {profile.model_key} bietet {spec.poe_standard} (ggf. reduzierte 6-GHz-Leistung)."
                    )
            else:
                estimated_poe_w += float(item.get("estimated_poe_w") or 15.4)

    if estimated_poe_w > profile.poe_budget_w:
        errors.append(
            f"PoE-Budget überschritten: {estimated_poe_w:.1f} W geschätzt > {profile.poe_budget_w:.1f} W Limit ({profile.model_key})."
        )
    elif estimated_poe_w > profile.poe_budget_w * 0.85:
        warnings.append(
            f"PoE-Auslastung hoch: {estimated_poe_w:.1f} W / {profile.poe_budget_w:.1f} W (>85 %)."
        )

    return {
        "valid": len(errors) == 0,
        "estimated_poe_w": round(estimated_poe_w, 1),
        "poe_budget_w": profile.poe_budget_w,
        "errors": errors,
        "warnings": warnings,
    }
