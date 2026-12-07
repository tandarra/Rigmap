/* Live weather + sea state from Open-Meteo (free, no key). Shared by both pages. */
(() => {
  const WMO = { 0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 80: "Showers",
    81: "Heavy showers", 82: "Violent showers", 95: "Thunderstorm", 96: "Thunderstorm, hail", 99: "Severe thunderstorm" };
  const compass = (d) => d == null ? "" : ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"][Math.round(d / 22.5) % 16];
  const f = (v, d = 1) => (v == null || isNaN(v) ? "—" : (+v).toFixed(d));

  async function render(el, lat, lon, offshore) {
    if (!el || lat == null) return;
    const wx = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,pressure_msl,visibility&wind_speed_unit=kn&timezone=auto`;
    const mx = `https://marine-api.open-meteo.com/v1/marine?latitude=${lat}&longitude=${lon}&current=wave_height,wave_direction,wave_period,swell_wave_height,swell_wave_period,swell_wave_direction,sea_surface_temperature&timezone=auto`;
    const windy = `https://www.windy.com/${lat.toFixed(3)}/${lon.toFixed(3)}?${lat.toFixed(3)},${lon.toFixed(3)},8`;
    el.innerHTML = `<div class="wx muted">Loading live weather…</div>`;
    try {
      const [w, m] = await Promise.all([fetch(wx).then((r) => r.json()), offshore ? fetch(mx).then((r) => r.json()).catch(() => null) : null]);
      const c = w.current || {}, s = (m && m.current) || {};
      el.innerHTML = `<div class="wx">
        <div class="wx-grid">
          <div><span>Conditions</span><b>${WMO[c.weather_code] ?? "—"}</b></div>
          <div><span>Air temp</span><b>${f(c.temperature_2m)} °C</b></div>
          <div><span>Wind</span><b>${f(c.wind_speed_10m, 0)} kn ${compass(c.wind_direction_10m)}</b></div>
          <div><span>Gusts</span><b>${f(c.wind_gusts_10m, 0)} kn</b></div>
          <div><span>Pressure</span><b>${f(c.pressure_msl, 0)} hPa</b></div>
          <div><span>Visibility</span><b>${c.visibility != null ? f(c.visibility / 1000, 0) + " km" : "—"}</b></div>
          ${offshore ? `<div><span>Sig. wave</span><b>${f(s.wave_height)} m · ${f(s.wave_period, 0)} s</b></div>
          <div><span>Swell</span><b>${f(s.swell_wave_height)} m ${compass(s.swell_wave_direction)}</b></div>
          <div><span>Sea temp</span><b>${f(s.sea_surface_temperature)} °C</b></div>` : ""}
        </div>
        <div class="wx-src">Model data at this position, ${c.time ? c.time.replace("T", " ") + " local" : "now"} ·
          <a href="${wx}" target="_blank" rel="noopener">Open-Meteo forecast</a>${offshore ? ` · <a href="${mx}" target="_blank" rel="noopener">marine</a>` : ""} ·
          <a href="${windy}" target="_blank" rel="noopener">Windy</a></div></div>`;
    } catch (e) {
      el.innerHTML = `<div class="wx muted">Live weather unavailable here. <a href="${windy}" target="_blank" rel="noopener">Open Windy at this position</a></div>`;
    }
  }
  window.RigWeather = { render };
})();
