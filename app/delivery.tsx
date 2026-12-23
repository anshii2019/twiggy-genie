import { useState } from "react";
import { LocateFixed, MapPin } from "lucide-react";
const centres: Record<string, number[]> = {
  Bengaluru: [12.9716, 77.5946],
  Mumbai: [19.076, 72.8777],
  Delhi: [28.6139, 77.209],
  Hyderabad: [17.385, 78.4867],
  Chennai: [13.0827, 80.2707],
  Pune: [18.5204, 73.8567],
};
export const cities = Object.keys(centres);
type Place = { city: string; address: string; lat?: number; lng?: number };
export function Delivery({ profile }: { profile: Place }) {
  const [city, choose] = useState(profile.city);
  const [address, edit] = useState(
    profile.address === "City centre" || profile.address === "Current location"
      ? ""
      : profile.address,
  );
  const [point, pin] = useState<number[] | null>(
    profile.lat != null && profile.lng != null
      ? [profile.lat, profile.lng]
      : null,
  );
  const [pending, wait] = useState(false);
  const [error, warn] = useState("");
  function change(next: string) {
    if (next !== city) {
      choose(next);
      edit("");
      pin(null);
    }
    warn("");
  }
  function locate() {
    if (!navigator.geolocation)
      return warn(
        "Location unavailable. Select your city and type the address.",
      );
    wait(true);
    warn("");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        wait(false);
        const { latitude: lat, longitude: lng } = coords;
        const distance = (x: string) =>
          111.2 *
          Math.hypot(
            centres[x][0] - lat,
            (centres[x][1] - lng) * Math.cos((lat * Math.PI) / 180),
          );
        const nearest = [...cities].sort(
          (a, b) => distance(a) - distance(b),
        )[0];
        if (distance(nearest) > 50)
          return warn(
            "Outside our six delivery areas. Select a supported city manually.",
          );
        change(nearest);
        pin([lat, lng]);
      },
      () => {
        wait(false);
        warn(
          "Couldn’t access your location. Allow location in Chrome or enter the address manually.",
        );
      },
      { timeout: 10000, maximumAge: 60000 },
    );
  }
  return (
    <fieldset className="grid gap-3 min-w-0">
      <button
        className="locate"
        type="button"
        disabled={pending}
        onClick={locate}
      >
        <LocateFixed size={18} />
        {pending ? "Finding location…" : "Use current location"}
      </button>
      <input type="hidden" name="lat" value={point?.[0] ?? ""} />
      <input type="hidden" name="lng" value={point?.[1] ?? ""} />
      {error && (
        <p role="alert" className="orange text-sm">
          {error}
        </p>
      )}
      {point && (
        <div className="flex gap-2 items-center text-sm text-green-800">
          <MapPin size={16} />
          GPS pin set near {city}
          <button
            type="button"
            className="underline ml-auto"
            onClick={() => pin(null)}
          >
            Remove pin
          </button>
        </div>
      )}
      <label>
        Delivery city
        <select
          name="city"
          value={city}
          disabled={pending}
          onChange={(e) => change(e.target.value)}
        >
          {cities.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </label>
      <label>
        Delivery address
        <input
          name="address"
          autoComplete="street-address"
          maxLength={240}
          value={address}
          onChange={(e) => edit(e.target.value)}
          placeholder="Flat, street, area or landmark"
        />
      </label>
      <p className="text-xs">
        {point
          ? "Your pin will be saved for delivery estimates. Check the address before saving."
          : "Without a GPS pin, delivery times use the city centre."}
      </p>
    </fieldset>
  );
}
