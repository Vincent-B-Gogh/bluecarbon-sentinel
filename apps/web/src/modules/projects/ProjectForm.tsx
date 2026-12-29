import { useState, type FormEvent } from "react";
import { Alert, Button, Input, Select } from "../../components/ui/Primitives";
import type { Project, ProjectCreatePayload, ProjectUpdatePayload } from "../../types/api";

interface ProjectFormProps {
  initial?: Project;
  onSubmit: (payload: ProjectCreatePayload | ProjectUpdatePayload) => Promise<void>;
  onCancel?: () => void;
  submitLabel?: string;
}

export function ProjectForm({
  initial,
  onSubmit,
  onCancel,
  submitLabel = "Create project",
}: ProjectFormProps) {
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [countryCode, setCountryCode] = useState(initial?.country_code ?? "IN");
  const [state, setState] = useState(initial?.state ?? "");
  const [district, setDistrict] = useState(initial?.district ?? "");
  const [siteName, setSiteName] = useState(initial?.site_name ?? "");
  const [latitude, setLatitude] = useState(
    initial?.latitude !== null && initial?.latitude !== undefined ? String(initial.latitude) : ""
  );
  const [longitude, setLongitude] = useState(
    initial?.longitude !== null && initial?.longitude !== undefined ? String(initial.longitude) : ""
  );
  const [areaHa, setAreaHa] = useState(
    initial?.area_ha !== null && initial?.area_ha !== undefined ? String(initial.area_ha) : ""
  );
  const [status, setStatus] = useState<"DRAFT" | "ACTIVE" | "ARCHIVED">(
    initial?.status ?? "DRAFT"
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setError(null);

    if (name.trim().length < 2) {
      setError("Project name must be at least 2 characters.");
      return;
    }

    const cleanCountry = countryCode.trim().toUpperCase();
    if (!/^[A-Z]{2}$/.test(cleanCountry)) {
      setError("Country code must be a 2-letter ISO code (e.g., IN).");
      return;
    }

    const hasLat = latitude.trim() !== "";
    const hasLon = longitude.trim() !== "";
    if (hasLat !== hasLon) {
      setError("Provide both latitude and longitude together, or leave both blank.");
      return;
    }

    let parsedLat: number | null = null;
    let parsedLon: number | null = null;
    if (hasLat && hasLon) {
      parsedLat = Number(latitude);
      parsedLon = Number(longitude);
      if (Number.isNaN(parsedLat) || parsedLat < -90 || parsedLat > 90) {
        setError("Latitude must be a number between -90 and 90.");
        return;
      }
      if (Number.isNaN(parsedLon) || parsedLon < -180 || parsedLon > 180) {
        setError("Longitude must be a number between -180 and 180.");
        return;
      }
    }

    let parsedArea: number | null = null;
    if (areaHa.trim() !== "") {
      parsedArea = Number(areaHa);
      if (Number.isNaN(parsedArea) || parsedArea <= 0) {
        setError("Declared area must be greater than 0 hectares.");
        return;
      }
    }

    const payload: ProjectCreatePayload | ProjectUpdatePayload = {
      name: name.trim(),
      description: description.trim() || null,
      country_code: cleanCountry,
      state: state.trim() || null,
      district: district.trim() || null,
      site_name: siteName.trim() || null,
      latitude: parsedLat,
      longitude: parsedLon,
      area_ha: parsedArea,
      ...(initial ? { status } : { ecosystem: "MANGROVE", status: status === "ACTIVE" ? "ACTIVE" : "DRAFT" }),
    };

    setSubmitting(true);
    try {
      await onSubmit(payload);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save project.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4" noValidate>
      {error && <Alert variant="error">{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label htmlFor="proj-name" className="mb-1 block text-xs font-medium text-slate-300">
            Project name *
          </label>
          <Input
            id="proj-name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g., Sundarbans West Mangrove Block A"
          />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="proj-desc" className="mb-1 block text-xs font-medium text-slate-300">
            Description
          </label>
          <textarea
            id="proj-desc"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Restoration scope, ecological context, or administrative notes"
            className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500"
          />
        </div>

        <div>
          <label htmlFor="proj-ecosystem" className="mb-1 block text-xs font-medium text-slate-300">
            Ecosystem
          </label>
          <Input id="proj-ecosystem" value="MANGROVE" disabled />
        </div>

        <div>
          <label htmlFor="proj-status" className="mb-1 block text-xs font-medium text-slate-300">
            Administrative status
          </label>
          <Select
            id="proj-status"
            value={status}
            onChange={(e) => setStatus(e.target.value as "DRAFT" | "ACTIVE" | "ARCHIVED")}
          >
            <option value="DRAFT">DRAFT</option>
            <option value="ACTIVE">ACTIVE</option>
            {initial && <option value="ARCHIVED">ARCHIVED</option>}
          </Select>
        </div>

        <div>
          <label htmlFor="proj-country" className="mb-1 block text-xs font-medium text-slate-300">
            Country code (ISO-2)
          </label>
          <Input
            id="proj-country"
            maxLength={2}
            value={countryCode}
            onChange={(e) => setCountryCode(e.target.value)}
            placeholder="IN"
          />
        </div>

        <div>
          <label htmlFor="proj-state" className="mb-1 block text-xs font-medium text-slate-300">
            State / Province
          </label>
          <Input
            id="proj-state"
            value={state}
            onChange={(e) => setState(e.target.value)}
            placeholder="e.g., West Bengal"
          />
        </div>

        <div>
          <label htmlFor="proj-district" className="mb-1 block text-xs font-medium text-slate-300">
            District
          </label>
          <Input
            id="proj-district"
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            placeholder="e.g., South 24 Parganas"
          />
        </div>

        <div>
          <label htmlFor="proj-site" className="mb-1 block text-xs font-medium text-slate-300">
            Site name
          </label>
          <Input
            id="proj-site"
            value={siteName}
            onChange={(e) => setSiteName(e.target.value)}
            placeholder="e.g., Sagar Island"
          />
        </div>

        <div>
          <label htmlFor="proj-lat" className="mb-1 block text-xs font-medium text-slate-300">
            Latitude (optional, WGS84)
          </label>
          <Input
            id="proj-lat"
            type="number"
            step="any"
            value={latitude}
            onChange={(e) => setLatitude(e.target.value)}
            placeholder="e.g., 21.7200"
          />
        </div>

        <div>
          <label htmlFor="proj-lon" className="mb-1 block text-xs font-medium text-slate-300">
            Longitude (optional, WGS84)
          </label>
          <Input
            id="proj-lon"
            type="number"
            step="any"
            value={longitude}
            onChange={(e) => setLongitude(e.target.value)}
            placeholder="e.g., 88.1200"
          />
        </div>

        <div>
          <label htmlFor="proj-area" className="mb-1 block text-xs font-medium text-slate-300">
            Declared area in hectares (optional)
          </label>
          <Input
            id="proj-area"
            type="number"
            step="any"
            min="0.01"
            value={areaHa}
            onChange={(e) => setAreaHa(e.target.value)}
            placeholder="Leave blank if unmeasured"
          />
        </div>
      </div>

      <div className="flex items-center justify-end gap-2 pt-2">
        {onCancel && (
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <Button type="submit" disabled={submitting}>
          {submitting ? "Saving..." : submitLabel}
        </Button>
      </div>
    </form>
  );
}
