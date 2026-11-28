use anyhow::{Result, bail};
use serde::{Deserialize, Serialize};

/// The scenario may override any one of the demo's three input speeds.
#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct InputSettings {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub typing_speed: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pointer_speed: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub scroll_speed: Option<f64>,
}

impl InputSettings {
    pub fn is_empty(&self) -> bool {
        self.typing_speed.is_none() && self.pointer_speed.is_none() && self.scroll_speed.is_none()
    }

    pub fn inherit(self, defaults: Self) -> Self {
        Self {
            typing_speed: self.typing_speed.or(defaults.typing_speed),
            pointer_speed: self.pointer_speed.or(defaults.pointer_speed),
            scroll_speed: self.scroll_speed.or(defaults.scroll_speed),
        }
    }

    pub fn validate(self) -> Result<()> {
        for (field, speed) in [
            ("typing_speed", self.typing_speed),
            ("pointer_speed", self.pointer_speed),
            ("scroll_speed", self.scroll_speed),
        ] {
            if speed.is_some_and(|value| !(0.25..=4.0).contains(&value)) {
                bail!("input.{field} must be between 0.25 and 4");
            }
        }
        Ok(())
    }
}
