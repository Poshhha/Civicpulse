import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

export default function ComplaintMiniMap({ latitude, longitude, title, height = 240 }) {
  const ref = useRef(null);

  useEffect(() => {
    if (!ref.current || latitude == null || longitude == null) return undefined;
    const map = L.map(ref.current, {
      zoomControl: true,
      scrollWheelZoom: false,
    }).setView([latitude, longitude], 15);

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);

    const marker = L.circleMarker([latitude, longitude], {
      radius: 9,
      color: '#22d3ee',
      fillColor: '#14b8a6',
      fillOpacity: 0.85,
      weight: 2.5,
    }).addTo(map);

    if (title) {
      const popup = document.createElement('span');
      popup.textContent = title;
      marker.bindPopup(popup);
    }

    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      map.remove();
    };
  }, [latitude, longitude, title]);

  if (latitude == null || longitude == null) return null;

  return (
    <div
      ref={ref}
      className="cp-map-dark"
      style={{
        height,
        width: '100%',
        borderRadius: 'var(--radius-md)',
        border: '1px solid var(--border-default)',
        overflow: 'hidden',
        zIndex: 0,
      }}
    />
  );
}
