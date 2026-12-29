import "@testing-library/jest-dom";
import { vi } from "vitest";

vi.mock("maplibre-gl", () => {
  class MockLngLatBounds {
    extend() {
      return this;
    }
  }
  class MockPopup {
    setHTML() {
      return this;
    }
  }
  class MockMarker {
    setLngLat() {
      return this;
    }
    setPopup() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {}
  }
  class MockMap {
    private sources = new Map<string, { setData: () => void; updateImage: () => void }>();
    private layers = new Set<string>();

    on(event: string, cb: () => void) {
      if (event === "load") {
        cb();
      }
    }
    isStyleLoaded() {
      return true;
    }
    addSource(id: string) {
      this.sources.set(id, { setData: vi.fn(), updateImage: vi.fn() });
    }
    getSource(id: string) {
      return this.sources.get(id);
    }
    removeSource(id: string) {
      this.sources.delete(id);
    }
    addLayer(layer: { id: string }) {
      if (layer?.id) {
        this.layers.add(layer.id);
      }
    }
    getLayer(id: string) {
      return this.layers.has(id) ? { id } : undefined;
    }
    removeLayer(id: string) {
      this.layers.delete(id);
    }
    setPaintProperty() {}
    addControl() {}
    fitBounds() {}
    setCenter() {}
    setZoom() {}
    remove() {}
  }
  return {
    default: {
      Map: MockMap,
      Marker: MockMarker,
      Popup: MockPopup,
      NavigationControl: class {},
      LngLatBounds: MockLngLatBounds,
    },
  };
});
