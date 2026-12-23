import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Crosshair, MapPin, RotateCcw } from 'lucide-react';
import { useI18n } from '../../i18n';
import { Alert } from '../ui/Card';

const PENANG_BOUNDS = [
  [5.0, 100.0],
  [5.7, 100.7],
];

const PENANG_CENTER = [5.36, 100.36];

function isInsidePenang(lat, lng) {
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= 5.0 &&
    lat <= 5.7 &&
    lng >= 100.0 &&
    lng <= 100.7
  );
}

export default function LocationPicker({ value, onChange }) {
  const { t } = useI18n();
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markerRef = useRef(null);
  const latestValueRef = useRef(value);
  const onChangeRef = useRef(onChange);

  const [geoError, setGeoError] = useState('');

  latestValueRef.current = value;
  onChangeRef.current = onChange;

  function applyCoordinates(lat, lng) {
    if (!isInsidePenang(lat, lng)) {
      setGeoError('resident.outsidePenang');
      return;
    }
    setGeoError('');
    const prev = latestValueRef.current || {};
    onChangeRef.current({
      latitude: Number(lat.toFixed(6)),
      longitude: Number(lng.toFixed(6)),
      address: prev.address || '',
      region: '',
      council: '',
    });
  }

  useEffect(() => {
    const map = L.map(containerRef.current, {
      maxBounds: PENANG_BOUNDS,
      maxBoundsViscosity: 1.0,
      minZoom: 10,
    }).setView(PENANG_CENTER, 11);

    mapRef.current = map;

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    map.on('click', (event) => {
      applyCoordinates(event.latlng.lat, event.latlng.lng);
    });

    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    observer.observe(containerRef.current);
    return () => {
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (!value || value.latitude == null || value.longitude == null) {
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
      return;
    }

    const latLng = [value.latitude, value.longitude];

    if (markerRef.current) {
      markerRef.current.setLatLng(latLng);
    } else {
      const markerIcon = L.divIcon({
        className: 'cp-pin-marker',
        html: '<div style="width:20px;height:20px;border-radius:50%;background:#22d3ee;border:3px solid #080f19;box-shadow:0 0 0 3px rgba(34,211,238,0.45);"></div>',
        iconSize: [20, 20],
        iconAnchor: [10, 10],
      });

      const marker = L.marker(latLng, {
        draggable: true,
        icon: markerIcon,
      }).addTo(map);

      marker.on('dragend', (e) => {
        const pos = e.target.getLatLng();
        if (!isInsidePenang(pos.lat, pos.lng)) {
          setGeoError('resident.outsidePenang');
          const prev = latestValueRef.current;
          if (prev) marker.setLatLng([prev.latitude, prev.longitude]);
          return;
        }
        applyCoordinates(pos.lat, pos.lng);
      });

      markerRef.current = marker;
    }
  }, [value?.latitude, value?.longitude]);

  function handleGeolocate() {
    if (!navigator.geolocation) {
      setGeoError('resident.geoUnavailable');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (!mapRef.current) return;
        const { latitude, longitude } = position.coords;
        if (!isInsidePenang(latitude, longitude)) {
          setGeoError('resident.outsidePenang');
          return;
        }
        applyCoordinates(latitude, longitude);
        mapRef.current.setView([latitude, longitude], 16);
      },
      () => {
        setGeoError('resident.geoDenied');
      },
      { timeout: 10000, enableHighAccuracy: true }
    );
  }

  function resetMap() {
    mapRef.current?.setView(PENANG_CENTER, 11);
  }

  return (
    <div className="cp-field">
      <div className="cp-flex-between">
        <div>
          <label className="cp-label">{t('resident.locationTitle')} *</label>
          <p className="cp-help">{t('resident.locationInstruction')}</p>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm" onClick={handleGeolocate}>
            <Crosshair size={14} />
            <span>{t('resident.useCurrentLocation')}</span>
          </button>
          <button type="button" className="cp-btn cp-btn-ghost cp-btn-sm" onClick={resetMap}>
            <RotateCcw size={14} />
            <span>{t('officer.radarResetView')}</span>
          </button>
        </div>
      </div>

      <div
        ref={containerRef}
        className="cp-map-dark"
        aria-label={t('resident.locationTitle')}
        style={{
          height: 340,
          width: '100%',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--border-default)',
          overflow: 'hidden',
          zIndex: 0,
        }}
      />

      {geoError && <Alert variant="warning">{t(geoError)}</Alert>}

      {value && value.latitude != null ? (
        <div className="cp-card-elevated cp-stack-sm" style={{ marginTop: 4 }}>
          <div className="cp-flex-between">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
              <MapPin size={15} style={{ color: 'var(--accent-cyan)' }} />
              <strong>{t('resident.coordinatesLabel')}:</strong>
              <span className="cp-mono">
                {value.latitude}, {value.longitude}
              </span>
            </span>
            {value.council && (
              <span className="cp-badge cp-badge-teal">
                {t(`councils.${value.council}`) || value.council}
              </span>
            )}
          </div>

          <div className="cp-grid-2">
            <div className="cp-field">
              <label className="cp-label" htmlFor="cp-address">
                {t('resident.addressLabel')} *
              </label>
              <input
                id="cp-address"
                className="cp-input"
                required
                maxLength={500}
                placeholder={t('resident.addressPlaceholder')}
                value={value.address}
                onChange={(e) => onChange({ ...value, address: e.target.value })}
              />
            </div>

            <div className="cp-field">
              <label className="cp-label" htmlFor="cp-region">
                {t('resident.regionLabel')} *
              </label>
              <select
                id="cp-region"
                className="cp-select"
                required
                value={value.region}
                onChange={(e) => {
                  const region = e.target.value;
                  const council =
                    region === 'island' ? 'MBPP' : region === 'mainland' ? 'MBSP' : '';
                  onChange({ ...value, region, council });
                }}
              >
                <option value="">{t('resident.chooseRegion')}</option>
                <option value="island">{t('regions.island')}</option>
                <option value="mainland">{t('regions.mainland')}</option>
                <option value="unknown">{t('regions.unknown')}</option>
              </select>
            </div>
          </div>

          <p className="cp-help">{t('resident.locationCaveat')}</p>
        </div>
      ) : (
        <p className="cp-help">{t('resident.noLocationSelected')}</p>
      )}
    </div>
  );
}
