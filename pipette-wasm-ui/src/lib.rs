use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Well {
    pub id: String,
    pub sample: String,
    pub color: String,
    pub volume_ul: f64,
    pub concentration_mg_ml: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppState {
    pub wells: Vec<Well>,
    pub source: Option<usize>,
    pub target: Option<usize>,
    pub transfer_ul: f64,
    pub status: String,
}

#[wasm_bindgen]
pub struct Simulator {
    state: AppState,
}

fn build_demo_wells() -> Vec<Well> {
    vec![
        Well {
            id: "A1".to_string(),
            sample: "Buffer".to_string(),
            color: "#67b7dc".to_string(),
            volume_ul: 220.0,
            concentration_mg_ml: 0.0,
        },
        Well {
            id: "A2".to_string(),
            sample: "Enzyme".to_string(),
            color: "#e57a44".to_string(),
            volume_ul: 140.0,
            concentration_mg_ml: 1.8,
        },
        Well {
            id: "A3".to_string(),
            sample: "Substrate".to_string(),
            color: "#7cdd8c".to_string(),
            volume_ul: 180.0,
            concentration_mg_ml: 2.2,
        },
        Well {
            id: "A4".to_string(),
            sample: "Control".to_string(),
            color: "#b4b4b4".to_string(),
            volume_ul: 200.0,
            concentration_mg_ml: 0.2,
        },
        Well {
            id: "A5".to_string(),
            sample: "Unknown-1".to_string(),
            color: "#c28aff".to_string(),
            volume_ul: 110.0,
            concentration_mg_ml: 0.9,
        },
        Well {
            id: "A6".to_string(),
            sample: "Unknown-2".to_string(),
            color: "#ff8ac4".to_string(),
            volume_ul: 130.0,
            concentration_mg_ml: 1.1,
        },
        Well {
            id: "B1".to_string(),
            sample: "Diluent".to_string(),
            color: "#6ad9d2".to_string(),
            volume_ul: 240.0,
            concentration_mg_ml: 0.0,
        },
        Well {
            id: "B2".to_string(),
            sample: "Marker".to_string(),
            color: "#ffb347".to_string(),
            volume_ul: 120.0,
            concentration_mg_ml: 3.1,
        },
        Well {
            id: "B3".to_string(),
            sample: "Wash".to_string(),
            color: "#8ad0ff".to_string(),
            volume_ul: 260.0,
            concentration_mg_ml: 0.0,
        },
        Well {
            id: "B4".to_string(),
            sample: "Reference".to_string(),
            color: "#f4d35e".to_string(),
            volume_ul: 150.0,
            concentration_mg_ml: 1.4,
        },
        Well {
            id: "B5".to_string(),
            sample: "Blank".to_string(),
            color: "#e5e5e5".to_string(),
            volume_ul: 210.0,
            concentration_mg_ml: 0.0,
        },
        Well {
            id: "B6".to_string(),
            sample: "Reserve".to_string(),
            color: "#8af5b2".to_string(),
            volume_ul: 170.0,
            concentration_mg_ml: 0.7,
        },
    ]
}

fn blend_colors(a: &str, b: &str) -> String {
    let parse = |hex: &str| -> Option<(u8, u8, u8)> {
        if hex.len() != 7 || !hex.starts_with('#') {
            return None;
        }
        let r = u8::from_str_radix(&hex[1..3], 16).ok()?;
        let g = u8::from_str_radix(&hex[3..5], 16).ok()?;
        let b = u8::from_str_radix(&hex[5..7], 16).ok()?;
        Some((r, g, b))
    };

    match (parse(a), parse(b)) {
        (Some((ar, ag, ab)), Some((br, bg, bb))) => {
            let r = ((ar as u16 + br as u16) / 2) as u8;
            let g = ((ag as u16 + bg as u16) / 2) as u8;
            let b = ((ab as u16 + bb as u16) / 2) as u8;
            format!("#{:02X}{:02X}{:02X}", r, g, b)
        }
        _ => "#aaaaaa".to_string(),
    }
}

#[wasm_bindgen]
impl Simulator {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Simulator {
        Simulator {
            state: AppState {
                wells: build_demo_wells(),
                source: None,
                target: None,
                transfer_ul: 20.0,
                status: "Select source and target wells, then run transfer.".to_string(),
            },
        }
    }

    pub fn reset(&mut self) {
        self.state.wells = build_demo_wells();
        self.state.source = None;
        self.state.target = None;
        self.state.transfer_ul = 20.0;
        self.state.status = "Simulator reset to demo state.".to_string();
    }

    pub fn load_wells_json(&mut self, wells_json: String) -> Result<(), JsValue> {
        let wells: Vec<Well> = serde_json::from_str(&wells_json)
            .map_err(|err| JsValue::from_str(&format!("Invalid well JSON: {}", err)))?;
        if wells.len() != 12 {
            return Err(JsValue::from_str("A deck must contain exactly 12 wells."));
        }
        self.state.wells = wells;
        self.state.source = None;
        self.state.target = None;
        self.state.transfer_ul = 20.0;
        self.state.status = "Loaded researched protocol deck.".to_string();
        Ok(())
    }

    pub fn set_source(&mut self, index: usize) -> Result<(), JsValue> {
        if index >= self.state.wells.len() {
            return Err(JsValue::from_str("Invalid source well index."));
        }
        self.state.source = Some(index);
        self.state.status = format!("Source selected: {}", self.state.wells[index].id);
        Ok(())
    }

    pub fn set_target(&mut self, index: usize) -> Result<(), JsValue> {
        if index >= self.state.wells.len() {
            return Err(JsValue::from_str("Invalid target well index."));
        }
        self.state.target = Some(index);
        self.state.status = format!("Target selected: {}", self.state.wells[index].id);
        Ok(())
    }

    pub fn set_transfer_ul(&mut self, volume_ul: f64) -> Result<(), JsValue> {
        if volume_ul <= 0.0 {
            return Err(JsValue::from_str("Transfer volume must be > 0 uL."));
        }
        self.state.transfer_ul = volume_ul;
        self.state.status = format!("Transfer volume set to {:.1} uL", volume_ul);
        Ok(())
    }

    pub fn transfer(&mut self) -> Result<String, JsValue> {
        let src_idx = self
            .state
            .source
            .ok_or_else(|| JsValue::from_str("Select a source well first."))?;
        let dst_idx = self
            .state
            .target
            .ok_or_else(|| JsValue::from_str("Select a target well first."))?;

        if src_idx == dst_idx {
            return Err(JsValue::from_str("Source and target cannot be the same well."));
        }

        let available = self.state.wells[src_idx].volume_ul;
        if available <= 0.0 {
            return Err(JsValue::from_str("Source well is empty."));
        }

        let moved = self.state.transfer_ul.min(available);

        let src_conc = self.state.wells[src_idx].concentration_mg_ml;
        let src_sample = self.state.wells[src_idx].sample.clone();
        let src_color = self.state.wells[src_idx].color.clone();

        let dst_old_vol = self.state.wells[dst_idx].volume_ul;
        let dst_old_conc = self.state.wells[dst_idx].concentration_mg_ml;

        self.state.wells[src_idx].volume_ul = (available - moved).max(0.0);
        self.state.wells[dst_idx].volume_ul = dst_old_vol + moved;

        if self.state.wells[dst_idx].volume_ul > 0.0 {
            let combined_mass = (dst_old_conc * dst_old_vol) + (src_conc * moved);
            self.state.wells[dst_idx].concentration_mg_ml = combined_mass / self.state.wells[dst_idx].volume_ul;
        }

        if self.state.wells[src_idx].volume_ul <= 0.001 {
            self.state.wells[src_idx].sample = "Empty".to_string();
            self.state.wells[src_idx].concentration_mg_ml = 0.0;
            self.state.wells[src_idx].color = "#d9d9d9".to_string();
        }

        if self.state.wells[dst_idx].sample == "Empty" || self.state.wells[dst_idx].sample == "Blank" {
            self.state.wells[dst_idx].sample = src_sample;
            self.state.wells[dst_idx].color = src_color;
        } else {
            self.state.wells[dst_idx].sample = format!("Mix({}, {})", self.state.wells[dst_idx].sample, src_sample);
            self.state.wells[dst_idx].color = blend_colors(&self.state.wells[dst_idx].color, &src_color);
        }

        let msg = format!(
            "Transferred {:.1} uL from {} to {}.",
            moved,
            self.state.wells[src_idx].id,
            self.state.wells[dst_idx].id
        );

        self.state.status = msg.clone();
        Ok(msg)
    }

    pub fn status(&self) -> String {
        self.state.status.clone()
    }

    pub fn state_json(&self) -> String {
        serde_json::to_string(&self.state).unwrap_or_else(|_| "{}".to_string())
    }
}
