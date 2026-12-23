// Offline survival & civilization-finder view for Garmin Instinct 3 Solar 45mm.

import Toybox.Graphics;
import Toybox.Lang;
import Toybox.Math;
import Toybox.Position;
import Toybox.System;
import Toybox.WatchUi;

class WhereAmIView extends WatchUi.View {

    public enum AppMode {
        MODE_WORLD = 0,
        MODE_COUNTRY = 1,
        MODE_SETTLEMENTS = 2
    }

    private const REDRAW_INTERVAL_MS as Number = 2500;
    private const AUTO_ZOOM_DELAY_MS as Number = 10000;
    private const WORLD_PAN_STEP as Number = 22;

    private const FALLBACK_SUB_X as Number = 114;
    private const FALLBACK_SUB_Y as Number = 0;
    private const FALLBACK_SUB_W as Number = 62;
    private const FALLBACK_SUB_H as Number = 62;

    private var _mode as AppMode = MODE_WORLD;
    private var _gpsActive as Boolean = false;

    private var _hasFix as Boolean = false;
    private var _isRoughFix as Boolean = true;
    private var _latDeg as Double = 0.0d;
    private var _lonDeg as Double = 0.0d;
    private var _quality as Position.Quality = Position.QUALITY_NOT_AVAILABLE;

    private var _country as GeoUtils.CountryMatch?;
    private var _adm1Match as GeoUtils.Adm1Match?;
    private var _top3 as Array<GeoUtils.SettlementResult> = [] as Array<GeoUtils.SettlementResult>;
    private var _adm1LookupDone as Boolean = false;
    private var _settlementsLookupDone as Boolean = false;
    private var _metaCache as Array?;
    private var _lastGeoUpdateLat as Double = 999.0d;
    private var _lastGeoUpdateLon as Double = 999.0d;

    private var _worldPanX as Number = 0;
    private var _countryZoom as Float = 1.0f;
    private var _selectedIdx as Number = 0;

    private var _lastRedrawMs as Number = 0;
    private var _autoZoomDeadlineMs as Number = 0;
    private var _autoZoomDone as Boolean = false;
    private var _blinkState as Boolean = false;

    function initialize() {
        View.initialize();
    }

    function onShow() as Void {
        startGps();
    }

    function onHide() as Void {
        stopGps();
    }

    public function startGps() as Void {
        if (!_gpsActive) {
            Position.enableLocationEvents(Position.LOCATION_CONTINUOUS, method(:onPosition));
            _gpsActive = true;
        }
    }

    public function stopGps() as Void {
        if (_gpsActive) {
            Position.enableLocationEvents(Position.LOCATION_DISABLE, null);
            _gpsActive = false;
        }
    }

    public function cycleMode() as Void {
        _autoZoomDone = true;
        if (_mode == MODE_WORLD) {
            _mode = MODE_COUNTRY;
            _countryZoom = 1.0f;
        } else if (_mode == MODE_COUNTRY) {
            _mode = MODE_SETTLEMENTS;
        } else {
            _mode = MODE_WORLD;
            _centerWorldPanOnPin();
        }
        _lastRedrawMs = System.getTimer();
        WatchUi.requestUpdate();
    }

    public function handleUp() as Void {
        _autoZoomDone = true;
        if (_mode == MODE_WORLD) {
            _worldPanX = (_worldPanX - WORLD_PAN_STEP + 352) % 352;
        } else if (_mode == MODE_COUNTRY) {
            _countryZoom *= 1.35f;
            if (_countryZoom > 8.0f) {
                _countryZoom = 8.0f;
            }
        } else {
            if (_top3.size() > 0) {
                _selectedIdx--;
                if (_selectedIdx < 0) {
                    _selectedIdx = _top3.size() - 1;
                }
            }
        }
        _lastRedrawMs = System.getTimer();
        WatchUi.requestUpdate();
    }

    public function handleDown() as Void {
        _autoZoomDone = true;
        if (_mode == MODE_WORLD) {
            _worldPanX = (_worldPanX + WORLD_PAN_STEP) % 352;
        } else if (_mode == MODE_COUNTRY) {
            _countryZoom /= 1.35f;
            if (_countryZoom < 0.7f) {
                _countryZoom = 0.7f;
            }
        } else {
            if (_top3.size() > 0) {
                _selectedIdx = (_selectedIdx + 1) % _top3.size();
            }
        }
        _lastRedrawMs = System.getTimer();
        WatchUi.requestUpdate();
    }

    public function onPosition(info as Position.Info) as Void {
        var now = System.getTimer();
        if (info == null) {
            return;
        }

        _quality = info.accuracy;
        var pos = info.position;

        if (pos != null && info.accuracy != Position.QUALITY_NOT_AVAILABLE) {
            var degs = pos.toDegrees();
            var rawLat = degs[0].toDouble();
            var rawLon = degs[1].toDouble();

            _isRoughFix = (info.accuracy == Position.QUALITY_LAST_KNOWN ||
                           info.accuracy == Position.QUALITY_POOR);
            if (_isRoughFix) {
                _latDeg = Math.round(rawLat).toDouble();
                _lonDeg = Math.round(rawLon).toDouble();
            } else {
                _latDeg = rawLat;
                _lonDeg = rawLon;
            }

            var wasFirstFix = !_hasFix;
            _hasFix = true;

            if (wasFirstFix) {
                _autoZoomDeadlineMs = now + AUTO_ZOOM_DELAY_MS;
                _centerWorldPanOnPin();
            } else if (!_autoZoomDone && _mode == MODE_WORLD && now >= _autoZoomDeadlineMs) {
                _autoZoomDone = true;
                _mode = MODE_COUNTRY;
                _countryZoom = 1.0f;
            }

            if (wasFirstFix || (now - _lastRedrawMs >= REDRAW_INTERVAL_MS)) {
                _refreshGeoLookupsIfNeeded(wasFirstFix);
                _blinkState = !_blinkState;
                _lastRedrawMs = now;
                WatchUi.requestUpdate();
            }
        } else if (!_hasFix && (now - _lastRedrawMs >= REDRAW_INTERVAL_MS)) {
            _blinkState = !_blinkState;
            _lastRedrawMs = now;
            WatchUi.requestUpdate();
        }
    }

    private function _refreshGeoLookupsIfNeeded(force as Boolean) as Void {
        var movedKm = GeoUtils.haversineKm(_latDeg, _lonDeg, _lastGeoUpdateLat, _lastGeoUpdateLon);
        if (!force && movedKm < 0.2d && _country != null) {
            return;
        }
        _lastGeoUpdateLat = _latDeg;
        _lastGeoUpdateLon = _lonDeg;

        _country = GeoUtils.findCountryAt(_latDeg, _lonDeg);
        _adm1Match = null;
        _adm1LookupDone = false;
        _top3 = [] as Array<GeoUtils.SettlementResult>;
        _settlementsLookupDone = false;
        _selectedIdx = 0;
    }

    private function _ensureAdm1Lookup() as Void {
        if (_adm1LookupDone || _country == null) {
            return;
        }
        _adm1LookupDone = true;
        var c = _country as GeoUtils.CountryMatch;
        var adm1 = GeoDataIndex.loadAdm1(c.iso);
        if (adm1 != null) {
            _adm1Match = GeoUtils.findAdm1InLoaded(adm1, _latDeg, _lonDeg);
        }
    }

    private function _ensureSettlementsLookup() as Void {
        if (_settlementsLookupDone || _country == null) {
            return;
        }
        _settlementsLookupDone = true;
        _top3 = GeoUtils.findTop3Nearest(_latDeg, _lonDeg);
        if (_selectedIdx >= _top3.size()) {
            _selectedIdx = 0;
        }
    }

    private function _centerWorldPanOnPin() as Void {
        var mapW = 352;
        var pinWorldX = (((_lonDeg + 180.0d) / 360.0d) * mapW).toNumber();
        _worldPanX = pinWorldX - 88;
        if (_worldPanX < 0) { _worldPanX = 0; }
        if (_worldPanX > mapW - 176) { _worldPanX = mapW - 176; }
    }

    function onUpdate(dc as Dc) as Void {
        var w = dc.getWidth();
        var h = dc.getHeight();

        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
        dc.clear();
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);

        var sub = _getSubscreenBounds();
        var subX = sub[0];
        var subY = sub[1];
        var subW = sub[2];
        var subH = sub[3];

        if (!_hasFix || _country == null) {
            _drawAcquiringScreen(dc, w, h, subX, subY, subW, subH);
            return;
        }

        if (_mode == MODE_WORLD) {
            _drawWorldMode(dc, w, h, subX, subY, subW, subH);
        } else if (_mode == MODE_COUNTRY) {
            _drawCountryMode(dc, w, h, subX, subY, subW, subH);
        } else {
            _drawSettlementsMode(dc, w, h, subX, subY, subW, subH);
        }
    }

    private function _getSubscreenBounds() as Array<Number> {
        if (WatchUi has :getSubscreen) {
            var box = WatchUi.getSubscreen();
            if (box != null) {
                var bx = box.x;
                var by = box.y;
                if (bx != null && by != null) {
                    return [bx, by, box.width, box.height];
                }
            }
        }
        return [FALLBACK_SUB_X, FALLBACK_SUB_Y, FALLBACK_SUB_W, FALLBACK_SUB_H];
    }

    // MODE 1 sub-window: crisp 4-bar GPS accuracy signal meter.
    private function _drawGpsBarsSubscreen(
        dc as Dc,
        subX as Number,
        subY as Number,
        subW as Number,
        subH as Number
    ) as Void {
        var bars = 0;
        if (_quality == Position.QUALITY_LAST_KNOWN) {
            bars = 1;
        } else if (_quality == Position.QUALITY_POOR) {
            bars = 2;
        } else if (_quality == Position.QUALITY_USABLE) {
            bars = 3;
        } else if (_quality == Position.QUALITY_GOOD) {
            bars = 4;
        }

        var cx = subX + (subW / 2);
        var baseY = subY + (subH / 2) + 12;
        var barW = 6;
        var gap = 3;
        var startX = cx - (((4 * barW) + (3 * gap)) / 2);

        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
        for (var i = 0; i < 4; i++) {
            var bh = 7 + (i * 5);
            var bx = startX + (i * (barW + gap));
            var by = baseY - bh;
            if (i < bars) {
                dc.fillRectangle(bx, by, barW, bh);
            } else {
                dc.drawRectangle(bx, by, barW, bh);
            }
        }
        dc.drawText(
            cx,
            baseY + 8,
            Graphics.FONT_XTINY,
            "GPS",
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER
        );
    }

    private function _drawTextSubscreen(
        dc as Dc,
        subX as Number,
        subY as Number,
        subW as Number,
        subH as Number,
        topText as String,
        bottomText as String
    ) as Void {
        var cx = subX + (subW / 2);
        var cy = subY + (subH / 2);
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
        dc.drawText(
            cx,
            cy - 8,
            Graphics.FONT_XTINY,
            topText,
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER
        );
        dc.drawText(
            cx,
            cy + 9,
            Graphics.FONT_XTINY,
            bottomText,
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER
        );
    }

    private function _drawAcquiringScreen(
        dc as Dc,
        w as Number,
        h as Number,
        subX as Number,
        subY as Number,
        subW as Number,
        subH as Number
    ) as Void {
        _drawGpsBarsSubscreen(dc, subX, subY, subW, subH);

        var leftCx = subX / 2;
        dc.drawText(leftCx, 30, Graphics.FONT_XTINY, "OFFLINE",
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);

        var cx = w / 2;
        var cy = (h / 2) + 8;
        dc.drawCircle(cx, cy, _blinkState ? 17 : 12);
        dc.drawLine(cx - 24, cy, cx - 8, cy);
        dc.drawLine(cx + 8, cy, cx + 24, cy);
        dc.drawLine(cx, cy - 24, cx, cy - 8);
        dc.drawLine(cx, cy + 8, cx, cy + 24);
        if (_blinkState) {
            dc.fillCircle(cx, cy, 3);
        }

        dc.drawText(cx, h - 42, Graphics.FONT_SMALL, "Acquiring GPS...",
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        dc.drawText(cx, h - 24, Graphics.FONT_XTINY, "Searching satellites",
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    // MODE 1: World Map (352x176 upright, seamless wrap-around pan left/right)
    private function _drawWorldMode(
        dc as Dc,
        w as Number,
        h as Number,
        subX as Number,
        subY as Number,
        subW as Number,
        subH as Number
    ) as Void {
        var c = _country as GeoUtils.CountryMatch;
        var mapW = h * 2;
        _worldPanX = _worldPanX % mapW;
        if (_worldPanX < 0) {
            _worldPanX += mapW;
        }

        // Only offset 0 and +mapW can ever intersect [0, w] when 0 <= _worldPanX < mapW.
        var wrapNeeded = (_worldPanX + w) > mapW;
        var meta = _metaCache;
        if (meta == null) {
            meta = GeoDataIndex.loadCountriesMeta();
            _metaCache = meta;
        }

        // Single pass over the 4 world chunks (halves JSON loads & avoids watchdog).
        for (var ch = 0; ch < GeoDataIndex.WORLD_CHUNK_COUNT; ch++) {
            var chunk = GeoDataIndex.loadWorldChunk(ch);
            if (chunk == null) {
                continue;
            }
            for (var i = 0; i < chunk.size(); i++) {
                var item = chunk[i] as Array;
                var cidx = item[0] as Number;
                var m = meta[cidx] as Array;
                var rawMinX = (((m[3] as Number) + 180) * mapW) / 360;
                var rawMaxX = (((m[4] as Number) + 180) * mapW) / 360;

                var vis0 = !((rawMaxX - _worldPanX) < 0 || (rawMinX - _worldPanX) > w);
                var vis1 = wrapNeeded && !((rawMaxX + mapW - _worldPanX) < 0 || (rawMinX + mapW - _worldPanX) > w);
                if (!vis0 && !vis1) {
                    continue;
                }

                var isCurrent = (cidx == c.index);
                var rings = item[1] as Array;
                for (var r = 0; r < rings.size(); r++) {
                    var flat = rings[r] as Array;
                    if (vis0) {
                        var pts0 = _projectRingWorld(flat, mapW, h, _worldPanX, w);
                        if (pts0 != null) {
                            if (isCurrent) {
                                dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
                                dc.fillPolygon(pts0 as Array<Graphics.Point2D>);
                                _applyCheckerboardMask(dc, pts0, w, h);
                            }
                            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
                            _strokeRing(dc, pts0);
                        }
                    }
                    if (vis1) {
                        var pts1 = _projectRingWorld(flat, mapW, h, _worldPanX - mapW, w);
                        if (pts1 != null) {
                            if (isCurrent) {
                                dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
                                dc.fillPolygon(pts1 as Array<Graphics.Point2D>);
                                _applyCheckerboardMask(dc, pts1, w, h);
                            }
                            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
                            _strokeRing(dc, pts1);
                        }
                    }
                }
            }
        }

        // Plot capital star inside current country on world map (wrapped cleanly).
        if (c.hasCapital) {
            var baseCapX = (((c.capLonDeg + 180.0d) / 360.0d) * mapW).toNumber();
            var capY = (((90.0d - c.capLatDeg) / 180.0d) * h).toNumber();
            var cx0 = baseCapX - _worldPanX;
            if (cx0 >= 0 && cx0 < w) {
                _drawCapitalStar(dc, cx0, capY, 4, false);
            }
            if (wrapNeeded) {
                var cx1 = baseCapX + mapW - _worldPanX;
                if (cx1 >= 0 && cx1 < w) {
                    _drawCapitalStar(dc, cx1, capY, 4, false);
                }
            }
        }

        // Plot GPS pin (wrapped cleanly).
        var basePx = (((_lonDeg + 180.0d) / 360.0d) * mapW).toNumber();
        var py = (((90.0d - _latDeg) / 180.0d) * h).toNumber();
        var px0 = basePx - _worldPanX;
        if (px0 >= -8 && px0 <= w + 8) {
            _drawPinMarker(dc, px0, py, _isRoughFix, false);
        }
        if (wrapNeeded) {
            var px1 = basePx + mapW - _worldPanX;
            if (px1 >= -8 && px1 <= w + 8) {
                _drawPinMarker(dc, px1, py, _isRoughFix, false);
            }
        }

        var subCx = subX + (subW / 2);
        var subCy = subY + (subH / 2);
        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
        dc.fillCircle(subCx, subCy, (subW / 2) + 2);
        _drawGpsBarsSubscreen(dc, subX, subY, subW, subH);

        var label = GeoUtils.truncateEllipsis(c.name, 16);
        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
        dc.fillRectangle(22, h - 22, w - 44, 18);
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
        dc.drawText(w / 2, h - 13, Graphics.FONT_XTINY, label,
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    // MODE 2: Country View (Up/Down = Zoom +/-, ADM1 grey + active WHITE)
    private function _drawCountryMode(
        dc as Dc,
        w as Number,
        h as Number,
        subX as Number,
        subY as Number,
        subW as Number,
        subH as Number
    ) as Void {
        _ensureAdm1Lookup();
        var c = _country as GeoUtils.CountryMatch;
        var adm1 = GeoDataIndex.loadAdm1(c.iso);
        var adm1Match = _adm1Match;
        var clim = (adm1Match != null) ? adm1Match.climate : c.climate;

        var viewX = 4;
        var viewY = subY + subH - 6;
        var viewW = w - 8;
        var viewH = h - viewY - 4;

        var spanLon = (c.maxLon - c.minLon).toDouble();
        var spanLat = (c.maxLat - c.minLat).toDouble();
        if (spanLon < 1.0d) { spanLon = 1.0d; }
        if (spanLat < 1.0d) { spanLat = 1.0d; }

        var midLat = (c.minLat + c.maxLat) * 0.5d;
        var cosLat = Math.cos(midLat * GeoUtils.DEG_TO_RAD).toDouble();
        if (cosLat < 0.25d) { cosLat = 0.25d; }

        var effSpanX = spanLon * cosLat;
        var baseScaleX = (viewW * 0.88d) / effSpanX;
        var baseScaleY = (viewH * 0.88d) / spanLat;
        var scale = (baseScaleX < baseScaleY ? baseScaleX : baseScaleY) * _countryZoom.toDouble();

        var centerLon = (_countryZoom > 1.05f) ? _lonDeg : ((c.minLon + c.maxLon) * 0.5d);
        var centerLat = (_countryZoom > 1.05f) ? _latDeg : midLat;
        var screenCx = viewX + (viewW / 2);
        var screenCy = viewY + (viewH / 2);

        if (adm1 != null) {
            var activeIdx = (adm1Match != null) ? adm1Match.index : -1;

            // Pass 1: native C-speed white fill for all non-active subdivisions.
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
            for (var i = 0; i < adm1.size(); i++) {
                if (i == activeIdx) {
                    continue;
                }
                var entry = adm1[i] as Array;
                var rings = entry[2] as Array;
                for (var r = 0; r < rings.size(); r++) {
                    var pts = _projectRingCountry(rings[r] as Array, 100.0d, centerLon, centerLat, cosLat, scale, screenCx, screenCy);
                    if (pts != null) {
                        dc.fillPolygon(pts as Array<Graphics.Point2D>);
                    }
                }
            }

            // Pass 2: single fast 50% checkerboard mask over the country viewport
            // (exact alternating pixel checkerboard using native diagonal drawLine calls).
            _applyCheckerboardRect(dc, viewX, viewY, viewW, viewH);

            // Pass 3: crisp subdivision borders over the grey stipple.
            dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_TRANSPARENT);
            for (var i2 = 0; i2 < adm1.size(); i2++) {
                if (i2 == activeIdx) {
                    continue;
                }
                var entry2 = adm1[i2] as Array;
                var rings2 = entry2[2] as Array;
                for (var r2 = 0; r2 < rings2.size(); r2++) {
                    var pts2 = _projectRingCountry(rings2[r2] as Array, 100.0d, centerLon, centerLat, cosLat, scale, screenCx, screenCy);
                    if (pts2 != null) {
                        _strokeRing(dc, pts2);
                    }
                }
            }

            // Pass 4: active subdivision in PURE WHITE on top with crisp black border.
            if (activeIdx >= 0 && activeIdx < adm1.size()) {
                var actEntry = adm1[activeIdx] as Array;
                var actRings = actEntry[2] as Array;
                for (var ar = 0; ar < actRings.size(); ar++) {
                    var apts = _projectRingCountry(actRings[ar] as Array, 100.0d, centerLon, centerLat, cosLat, scale, screenCx, screenCy);
                    if (apts != null) {
                        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
                        dc.fillPolygon(apts as Array<Graphics.Point2D>);
                        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_TRANSPARENT);
                        _strokeRing(dc, apts);
                    }
                }
            }
        } else {
            for (var ch = 0; ch < GeoDataIndex.WORLD_CHUNK_COUNT; ch++) {
                var chunk = GeoDataIndex.loadWorldChunk(ch);
                if (chunk == null) {
                    continue;
                }
                for (var j = 0; j < chunk.size(); j++) {
                    var item = chunk[j] as Array;
                    if ((item[0] as Number) == c.index) {
                        var wrings = item[1] as Array;
                        for (var wr = 0; wr < wrings.size(); wr++) {
                            var wpts = _projectRingCountry(wrings[wr] as Array, 1.0d, centerLon, centerLat, cosLat, scale, screenCx, screenCy);
                            if (wpts != null) {
                                dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
                                dc.fillPolygon(wpts as Array<Graphics.Point2D>);
                                _applyCheckerboardMask(dc, wpts, w, h);
                                dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
                                _strokeRing(dc, wpts);
                            }
                        }
                    }
                }
            }
        }

        // Draw crisp star at the country's capital!
        if (c.hasCapital) {
            var capX = screenCx + ((c.capLonDeg - centerLon) * cosLat * scale).toNumber();
            var capY = screenCy - ((c.capLatDeg - centerLat) * scale).toNumber();
            if (capX >= 2 && capX < w - 2 && capY >= viewY && capY < h - 2) {
                _drawCapitalStar(dc, capX, capY, 5, true);
            }
        }

        var pinX = screenCx + ((_lonDeg - centerLon) * cosLat * scale).toNumber();
        var pinY = screenCy - ((_latDeg - centerLat) * scale).toNumber();
        _drawPinMarker(dc, pinX, pinY, _isRoughFix, adm1Match != null);

        var subCx = subX + (subW / 2);
        var subCy = subY + (subH / 2);
        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
        dc.fillCircle(subCx, subCy, (subW / 2) + 2);
        _drawTextSubscreen(dc, subX, subY, subW, subH, "CLIM", clim);

        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
        dc.fillRectangle(0, 0, subX - 2, viewY);
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);

        var leftCx = (subX - 2) / 2;
        var subName = (adm1Match != null) ? adm1Match.name : c.name;
        var fullLine = c.name + ", " + subName;
        if (adm1Match == null) {
            dc.drawText(leftCx, 28, Graphics.FONT_XTINY, GeoUtils.truncateEllipsis(c.name, 13),
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        } else if (fullLine.length() <= 13) {
            dc.drawText(leftCx, 28, Graphics.FONT_XTINY, fullLine,
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        } else {
            dc.drawText(leftCx, 20, Graphics.FONT_XTINY, c.iso,
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
            dc.drawText(leftCx, 36, Graphics.FONT_XTINY, GeoUtils.truncateEllipsis(subName, 12),
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        }
    }

    // MODE 3: Full Country + Subdiv + 3 Nearest Settlements + DDM Coords
    private function _drawSettlementsMode(
        dc as Dc,
        w as Number,
        h as Number,
        subX as Number,
        subY as Number,
        subW as Number,
        subH as Number
    ) as Void {
        _ensureSettlementsLookup();
        var c = _country as GeoUtils.CountryMatch;
        var adm1Match = _adm1Match;
        var top3 = _top3;

        var walkText = "--";
        if (top3.size() > 0) {
            walkText = GeoUtils.formatWalkingTime(top3[_selectedIdx].distanceKm);
        }
        _drawTextSubscreen(dc, subX, subY, subW, subH, "WALK", walkText);

        var leftCx = (subX - 2) / 2;
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
        dc.drawText(leftCx, 20, Graphics.FONT_XTINY, GeoUtils.truncateEllipsis(c.name, 13),
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        if (adm1Match != null) {
            dc.drawText(leftCx, 38, Graphics.FONT_XTINY, GeoUtils.truncateEllipsis(adm1Match.name, 13),
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        } else {
            dc.drawText(leftCx, 38, Graphics.FONT_XTINY, c.climate,
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        }

        // Push list clearly below the top-right circular sub-window bezel.
        var listY = subY + subH + 4;
        dc.drawLine(10, listY - 2, w - 10, listY - 2);

        if (top3.size() == 0) {
            dc.drawText(w / 2, listY + 34, Graphics.FONT_SMALL, "No data",
                Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
            return;
        }

        var rowH = 19;
        for (var i = 0; i < top3.size(); i++) {
            var s = top3[i];
            var ry = listY + (i * rowH);
            var isSel = (i == _selectedIdx);

            if (isSel) {
                dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
                dc.fillRectangle(6, ry, w - 12, rowH - 1);
                dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_TRANSPARENT);
            } else {
                dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
            }

            var leftLabel = GeoUtils.truncateEllipsis(s.name, 13);
            var rightLabel = GeoUtils.formatDistanceShort(s.distanceKm) + " " + s.cardinal;

            dc.drawText(10, ry + ((rowH - 1) / 2), Graphics.FONT_XTINY, leftLabel,
                Graphics.TEXT_JUSTIFY_LEFT | Graphics.TEXT_JUSTIFY_VCENTER);
            dc.drawText(w - 10, ry + ((rowH - 1) / 2), Graphics.FONT_XTINY, rightLabel,
                Graphics.TEXT_JUSTIFY_RIGHT | Graphics.TEXT_JUSTIFY_VCENTER);
        }

        var sel = top3[_selectedIdx];
        var coordY = listY + (3 * rowH) + 3;
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
        dc.drawText(w / 2, coordY + 7, Graphics.FONT_XTINY, GeoUtils.formatCoordDDM(sel.latDeg, true),
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        dc.drawText(w / 2, coordY + 22, Graphics.FONT_XTINY, GeoUtils.formatCoordDDM(sel.lonDeg, false),
            Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
    }

    private function _projectRingWorld(
        flat as Array,
        mapW as Number,
        mapH as Number,
        panX as Number,
        screenW as Number
    ) as Array<Array<Number>>? {
        var n = flat.size();
        if (n < 6) {
            return null;
        }
        var pts = [] as Array<Array<Number>>;
        var minX = 9999;
        var maxX = -9999;
        var prevX = -9999;
        var prevY = -9999;

        for (var i = 0; i < n; i += 2) {
            var x = ((((flat[i] as Number) + 180) * mapW) / 360) - panX;
            var y = ((90 - (flat[i + 1] as Number)) * mapH) / 180;
            if (x < minX) { minX = x; }
            if (x > maxX) { maxX = x; }
            if (x != prevX || y != prevY) {
                pts.add([x, y]);
                prevX = x;
                prevY = y;
            }
        }

        if (maxX < 0 || minX > screenW || pts.size() < 3) {
            return null;
        }
        return pts;
    }

    private function _projectRingCountry(
        flat as Array,
        scaleDiv as Double,
        centerLon as Double,
        centerLat as Double,
        cosLat as Double,
        scale as Double,
        screenCx as Number,
        screenCy as Number
    ) as Array<Array<Number>>? {
        var n = flat.size();
        if (n < 6) {
            return null;
        }
        var pts = [] as Array<Array<Number>>;
        var prevX = -9999;
        var prevY = -9999;
        for (var i = 0; i < n; i += 2) {
            var lon = (flat[i] as Number).toDouble() / scaleDiv;
            var lat = (flat[i + 1] as Number).toDouble() / scaleDiv;
            var x = screenCx + ((lon - centerLon) * cosLat * scale).toNumber();
            var y = screenCy - ((lat - centerLat) * scale).toNumber();
            if (x != prevX || y != prevY) {
                pts.add([x, y]);
                prevX = x;
                prevY = y;
            }
        }
        return pts.size() >= 3 ? pts : null;
    }

    private function _strokeRing(dc as Dc, pts as Array<Array<Number>>) as Void {
        var n = pts.size();
        for (var i = 0; i < n; i++) {
            var a = pts[i];
            var b = pts[(i + 1) % n];
            dc.drawLine(a[0], a[1], b[0], b[1]);
        }
    }

    // Exact 50% checkerboard "grey" mask using native diagonal drawLine calls
    // (colors every pixel where (x + y) % 2 == 0 black). Fast enough to never trip watchdog.
    private function _applyCheckerboardRect(
        dc as Dc,
        rx as Number,
        ry as Number,
        rw as Number,
        rh as Number
    ) as Void {
        if (rw <= 0 || rh <= 0) {
            return;
        }
        dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_TRANSPARENT);
        var xMax = rx + rw - 1;
        var yMax = ry + rh - 1;
        var sStart = rx + ry;
        if ((sStart & 1) != 0) {
            sStart++;
        }
        var sEnd = xMax + yMax;
        for (var s = sStart; s <= sEnd; s += 2) {
            var x0 = s - yMax;
            var y0 = yMax;
            if (x0 < rx) {
                x0 = rx;
                y0 = s - rx;
            }
            var x1 = xMax;
            var y1 = s - xMax;
            if (y1 < ry) {
                y1 = ry;
                x1 = s - ry;
            }
            dc.drawLine(x0, y0, x1, y1);
        }
    }

    // Apply checkerboard mask strictly over a polygon's clamped screen bounding box.
    private function _applyCheckerboardMask(
        dc as Dc,
        pts as Array<Array<Number>>,
        screenW as Number,
        screenH as Number
    ) as Void {
        var n = pts.size();
        if (n < 3) {
            return;
        }
        var minX = screenW;
        var maxX = 0;
        var minY = screenH;
        var maxY = 0;
        for (var i = 0; i < n; i++) {
            var px = pts[i][0];
            var py = pts[i][1];
            if (px < minX) { minX = px; }
            if (px > maxX) { maxX = px; }
            if (py < minY) { minY = py; }
            if (py > maxY) { maxY = py; }
        }
        if (minX < 0) { minX = 0; }
        if (minY < 0) { minY = 0; }
        if (maxX >= screenW) { maxX = screenW - 1; }
        if (maxY >= screenH) { maxY = screenH - 1; }
        _applyCheckerboardRect(dc, minX, minY, (maxX - minX) + 1, (maxY - minY) + 1);
    }

    // Crisp high-contrast 5-point star marker for a country's capital.
    private function _drawCapitalStar(
        dc as Dc,
        cx as Number,
        cy as Number,
        radius as Number,
        outlineHalo as Boolean
    ) as Void {
        var rOuter = radius.toDouble();
        var rInner = rOuter * 0.42d;
        var pts = [] as Array<Graphics.Point2D>;
        for (var i = 0; i < 10; i++) {
            var angle = (-90.0d + (i * 36.0d)) * GeoUtils.DEG_TO_RAD;
            var r = ((i & 1) == 0) ? rOuter : rInner;
            var x = cx + (Math.cos(angle) * r).toNumber();
            var y = cy + (Math.sin(angle) * r).toNumber();
            pts.add([x, y]);
        }
        if (outlineHalo) {
            dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
            dc.fillCircle(cx, cy, radius + 1);
        }
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_WHITE);
        dc.fillPolygon(pts);
    }

    private function _drawPinMarker(
        dc as Dc,
        px as Number,
        py as Number,
        isRough as Boolean,
        darkOnWhite as Boolean
    ) as Void {
        if (darkOnWhite) {
            dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_TRANSPARENT);
            if (isRough) {
                dc.drawCircle(px, py, 5);
                dc.drawPoint(px, py);
            } else {
                dc.drawLine(px - 6, py, px + 6, py);
                dc.drawLine(px, py - 6, px, py + 6);
                dc.fillCircle(px, py, 2);
            }
        } else {
            dc.setColor(Graphics.COLOR_BLACK, Graphics.COLOR_BLACK);
            dc.fillCircle(px, py, 5);
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
            if (isRough) {
                dc.drawCircle(px, py, 4);
                dc.drawPoint(px, py);
            } else {
                dc.drawLine(px - 6, py, px - 2, py);
                dc.drawLine(px + 2, py, px + 6, py);
                dc.drawLine(px, py - 6, px, py - 2);
                dc.drawLine(px, py + 2, px, py + 6);
                dc.fillCircle(px, py, 2);
            }
        }
    }
}
