// Offline geographic math, point-in-polygon lookup, settlement ranking,
// climate/walking-time formatting, and DDM coordinate formatting.

import Toybox.Lang;
import Toybox.Math;

module GeoUtils {

    const EARTH_RADIUS_KM as Double = 6371.0d;
    const DEG_TO_RAD as Double = 0.017453292519943295d;
    const RAD_TO_DEG as Double = 57.29577951308232d;
    const WALK_SPEED_KMH as Double = 4.5d;

    const CARDINALS as Array<String> = [
        "N", "NE", "E", "SE", "S", "SW", "W", "NW"
    ];

    class CountryMatch {
        public var index as Number;
        public var iso as String;
        public var name as String;
        public var climate as String;
        public var minLon as Number;
        public var maxLon as Number;
        public var minLat as Number;
        public var maxLat as Number;
        public var hasCapital as Boolean;
        public var capLonDeg as Double;
        public var capLatDeg as Double;

        public function initialize(
            idx as Number,
            cIso as String,
            cName as String,
            cClim as String,
            x0 as Number,
            x1 as Number,
            y0 as Number,
            y1 as Number,
            cHasCap as Boolean,
            cCapLon as Double,
            cCapLat as Double
        ) {
            index = idx;
            iso = cIso;
            name = cName;
            climate = cClim;
            minLon = x0;
            maxLon = x1;
            minLat = y0;
            maxLat = y1;
            hasCapital = cHasCap;
            capLonDeg = cCapLon;
            capLatDeg = cCapLat;
        }
    }

    class Adm1Match {
        public var name as String;
        public var climate as String;
        public var index as Number;

        public function initialize(aName as String, aClim as String, aIdx as Number) {
            name = aName;
            climate = aClim;
            index = aIdx;
        }
    }

    class SettlementResult {
        public var name as String;
        public var iso as String;
        public var adm1 as String;
        public var latDeg as Double;
        public var lonDeg as Double;
        public var distanceKm as Double;
        public var bearingDeg as Number;
        public var cardinal as String;

        public function initialize(
            sName as String,
            sIso as String,
            sAdm1 as String,
            sLat as Double,
            sLon as Double,
            dKm as Double,
            bDeg as Number,
            card as String
        ) {
            name = sName;
            iso = sIso;
            adm1 = sAdm1;
            latDeg = sLat;
            lonDeg = sLon;
            distanceKm = dKm;
            bearingDeg = bDeg;
            cardinal = card;
        }
    }

    // Ray-casting point-in-polygon on flat [x0, y0, x1, y1, ...] integer ring.
    // Returns true if (px, py) lies inside the ring.
    function pointInFlatRing(px as Double, py as Double, ring as Array) as Boolean {
        var n = ring.size();
        if (n < 6) {
            return false;
        }
        var inside = false;
        var j = n - 2;
        for (var i = 0; i < n; i += 2) {
            var xi = (ring[i] as Number).toDouble();
            var yi = (ring[i + 1] as Number).toDouble();
            var xj = (ring[j] as Number).toDouble();
            var yj = (ring[j + 1] as Number).toDouble();

            var intersect = ((yi > py) != (yj > py));
            if (intersect) {
                var denom = yj - yi;
                if (denom != 0.0d) {
                    var xCross = ((xj - xi) * (py - yi) / denom) + xi;
                    if (px < xCross) {
                        inside = !inside;
                    }
                }
            }
            j = i;
        }
        return inside;
    }

    function haversineKm(lat1Deg as Double, lon1Deg as Double, lat2Deg as Double, lon2Deg as Double) as Double {
        var lat1 = lat1Deg * DEG_TO_RAD;
        var lat2 = lat2Deg * DEG_TO_RAD;
        var dLat = (lat2Deg - lat1Deg) * DEG_TO_RAD;
        var dLon = (lon2Deg - lon1Deg) * DEG_TO_RAD;

        var sinHalfLat = Math.sin(dLat * 0.5d);
        var sinHalfLon = Math.sin(dLon * 0.5d);
        var a = (sinHalfLat * sinHalfLat) +
                (Math.cos(lat1) * Math.cos(lat2) * sinHalfLon * sinHalfLon);

        if (a > 1.0d) {
            a = 1.0d;
        } else if (a < 0.0d) {
            a = 0.0d;
        }
        var c = 2.0d * Math.atan2(Math.sqrt(a), Math.sqrt(1.0d - a));
        return EARTH_RADIUS_KM * c;
    }

    function bearingDegrees(lat1Deg as Double, lon1Deg as Double, lat2Deg as Double, lon2Deg as Double) as Number {
        var lat1 = lat1Deg * DEG_TO_RAD;
        var lat2 = lat2Deg * DEG_TO_RAD;
        var dLon = (lon2Deg - lon1Deg) * DEG_TO_RAD;

        var y = Math.sin(dLon) * Math.cos(lat2);
        var x = (Math.cos(lat1) * Math.sin(lat2)) -
                (Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon));

        var deg = (Math.atan2(y, x) * RAD_TO_DEG).toNumber() % 360;
        if (deg < 0) {
            deg += 360;
        }
        return deg;
    }

    function bearingToCardinal(deg as Number) as String {
        var idx = ((deg + 22) / 45) % 8;
        if (idx < 0) {
            idx += 8;
        }
        return CARDINALS[idx];
    }

    // Find the country containing (latDeg, lonDeg) using streaming chunks so peak RAM stays tiny.
    function findCountryAt(latDeg as Double, lonDeg as Double) as CountryMatch {
        var meta = GeoDataIndex.loadCountriesMeta();
        var count = meta.size();
        var bestIdx = -1;

        for (var c = 0; c < GeoDataIndex.WORLD_CHUNK_COUNT; c++) {
            var chunk = GeoDataIndex.loadWorldChunk(c);
            if (chunk == null) {
                continue;
            }
            for (var i = 0; i < chunk.size(); i++) {
                var item = chunk[i] as Array;
                var cidx = item[0] as Number;
                var m = meta[cidx] as Array;
                var minLon = (m[3] as Number).toDouble();
                var maxLon = (m[4] as Number).toDouble();
                var minLat = (m[5] as Number).toDouble();
                var maxLat = (m[6] as Number).toDouble();
                if (lonDeg < minLon || lonDeg > maxLon || latDeg < minLat || latDeg > maxLat) {
                    continue;
                }
                var rings = item[1] as Array;
                for (var r = 0; r < rings.size(); r++) {
                    if (pointInFlatRing(lonDeg, latDeg, rings[r] as Array)) {
                        bestIdx = cidx;
                        break;
                    }
                }
                if (bestIdx >= 0) {
                    break;
                }
            }
            if (bestIdx >= 0) {
                break;
            }
        }

        if (bestIdx < 0) {
            var bestDist = 999999.0d;
            bestIdx = 0;
            for (var k = 0; k < count; k++) {
                var mk = meta[k] as Array;
                var midLon = ((mk[3] as Number) + (mk[4] as Number)) * 0.5d;
                var midLat = ((mk[5] as Number) + (mk[6] as Number)) * 0.5d;
                var d = haversineKm(latDeg, lonDeg, midLat, midLon);
                if (d < bestDist) {
                    bestDist = d;
                    bestIdx = k;
                }
            }
        }

        var win = meta[bestIdx] as Array;
        var capLon10 = win[7] as Number;
        var capLat10 = win[8] as Number;
        var hasCap = (capLon10 != -9999 && capLat10 != -9999);
        return new CountryMatch(
            bestIdx,
            win[0] as String,
            win[1] as String,
            win[2] as String,
            win[3] as Number,
            win[4] as Number,
            win[5] as Number,
            win[6] as Number,
            hasCap,
            capLon10.toDouble() / 10.0d,
            capLat10.toDouble() / 10.0d
        );
    }

    // Find the first-level administrative subdivision inside an ADM1 array (coords scaled x100).
    function findAdm1InLoaded(adm1 as Array, latDeg as Double, lonDeg as Double) as Adm1Match? {
        var px = lonDeg * 100.0d;
        var py = latDeg * 100.0d;
        for (var i = 0; i < adm1.size(); i++) {
            var entry = adm1[i] as Array;
            var rings = entry[2] as Array;
            for (var r = 0; r < rings.size(); r++) {
                if (pointInFlatRing(px, py, rings[r] as Array)) {
                    return new Adm1Match(entry[0] as String, entry[1] as String, i);
                }
            }
        }
        return null;
    }

    // Scan city buckets (with spatial pruning first, expanding if fewer than 3 found)
    // and return up to 3 closest settlements ranked by Haversine distance.
    function findTop3Nearest(latDeg as Double, lonDeg as Double) as Array<SettlementResult> {
        var top = [] as Array<SettlementResult>;
        var padList = [6000, 18000, 360000];

        var latScaled = (latDeg * 1000.0d).toNumber();
        var lonScaled = (lonDeg * 1000.0d).toNumber();
        var scanned = {} as Dictionary<Number, Boolean>;

        for (var p = 0; p < padList.size(); p++) {
            var pad = padList[p];
            for (var b = 0; b < GeoDataIndex.CITY_BUCKET_COUNT; b++) {
                if (scanned.hasKey(b)) {
                    continue;
                }
                var bb = GeoDataIndex.CITY_BUCKET_BOUNDS[b];
                if (p < 2) {
                    if (latScaled < (bb[1] - pad) || latScaled > (bb[2] + pad) ||
                        lonScaled < (bb[3] - pad) || lonScaled > (bb[4] + pad)) {
                        continue;
                    }
                }
                scanned.put(b, true);
                var bucket = GeoDataIndex.loadCityBucket(b);
                if (bucket == null) {
                    continue;
                }
                for (var i = 0; i < bucket.size(); i++) {
                    var e = bucket[i] as Array;
                    var sLat = (e[3] as Number).toDouble() / 1000.0d;
                    var sLon = (e[4] as Number).toDouble() / 1000.0d;
                    var d = haversineKm(latDeg, lonDeg, sLat, sLon);

                    if (top.size() < 3 || d < top[2].distanceKm) {
                        var brng = bearingDegrees(latDeg, lonDeg, sLat, sLon);
                        var res = new SettlementResult(
                            e[0] as String,
                            e[1] as String,
                            e[2] as String,
                            sLat,
                            sLon,
                            d,
                            brng,
                            bearingToCardinal(brng)
                        );
                        top = _insertTop3(top, res);
                    }
                }
            }
            if (top.size() >= 3 && p < 2) {
                break;
            }
        }
        return top;
    }

    function _insertTop3(list as Array<SettlementResult>, item as SettlementResult) as Array<SettlementResult> {
        var out = [] as Array<SettlementResult>;
        var inserted = false;
        for (var i = 0; i < list.size(); i++) {
            if (!inserted && item.distanceKm < list[i].distanceKm) {
                out.add(item);
                inserted = true;
            }
            if (out.size() < 3) {
                out.add(list[i]);
            }
        }
        if (!inserted && out.size() < 3) {
            out.add(item);
        }
        return out;
    }

    function formatDistanceShort(km as Double) as String {
        if (km < 1.0d) {
            return (km * 1000.0d).toNumber().toString() + "m";
        } else if (km < 10.0d) {
            return km.format("%.1f") + "km";
        } else if (km < 1000.0d) {
            return km.format("%.0f") + "km";
        } else {
            return (km / 1000.0d).format("%.1f") + "K";
        }
    }

    // Approximate walking time at 4.5 km/h hiking pace (fits 62x62 sub-window).
    function formatWalkingTime(km as Double) as String {
        var hours = km / WALK_SPEED_KMH;
        if (hours < 1.0d) {
            var mins = (hours * 60.0d).toNumber();
            if (mins < 1) { mins = 1; }
            return mins.toString() + "m";
        } else if (hours < 24.0d) {
            return hours.format("%.1f") + "h";
        } else {
            var days = hours / 24.0d;
            if (days > 99.0d) {
                return ">99d";
            }
            return days.format("%.1f") + "d";
        }
    }

    // Format latitude or longitude as Degrees & Decimal Minutes (3 decimals)
    // Example: 44°25.800'N
    function formatCoordDDM(deg as Double, isLat as Boolean) as String {
        var absVal = deg < 0.0d ? -deg : deg;
        var wholeDeg = Math.floor(absVal).toNumber();
        var minutes = (absVal - wholeDeg.toDouble()) * 60.0d;
        var hemi = isLat ? (deg >= 0.0d ? "N" : "S") : (deg >= 0.0d ? "E" : "W");
        return wholeDeg.toString() + "°" + minutes.format("%.3f") + "'" + hemi;
    }

    function truncateEllipsis(text as String, maxLen as Number) as String {
        if (text.length() <= maxLen) {
            return text;
        }
        if (maxLen <= 3) {
            var tiny = text.substring(0, maxLen);
            return tiny != null ? tiny : text;
        }
        var part = text.substring(0, maxLen - 3);
        return (part != null ? part : text) + "...";
    }
}
