// Shared by every 3D shader: tools/build_shaders.py puts it after the #version line.
// Colours in the uniform block are linear. Positions are zone-local: world x / z minus zone.xy.

layout(std140, binding = 0) uniform Frame {
    mat4 viewProj;
    mat4 invViewProj;
    mat4 lightViewProj;
    vec4 camPos;      // xyz camera, w: time in seconds
    vec4 sunDir;      // xyz towards the sun, w: shadow strength (0 = no shadows)
    vec4 sunColor;    // rgb, w: exposure
    vec4 skyTop;      // rgb zenith, w: ambient strength
    vec4 skyHorizon;  // rgb horizon and fog, w: fog density
    vec4 groundCol;   // rgb light bounced off the ground, w: look-inside height (nothing above it is drawn)
    vec4 zone;        // xy: world x / z of the zone origin, z: sea surface height, w: water animation (0 / 1)
    vec4 extra;       // x: 1 / shadow map size, y: flags (1 = texture y points down, 2 = clip depth 0..1),
                      // z, w: zone width and depth in cells
} f;

// position in the sun's shadow map: xy texture coordinates, z depth to compare
vec3 shadowCoord(vec3 pos) {
    vec4 lp = f.lightViewProj * vec4(pos, 1.0);
    vec3 p = lp.xyz / lp.w;
    vec2 uv = p.xy * 0.5 + 0.5;
    float fl = f.extra.y;
    if (mod(fl, 2.0) >= 1.0)
        uv.y = 1.0 - uv.y;
    float z = fl >= 2.0 ? p.z : p.z * 0.5 + 0.5;
    return vec3(uv, z);
}

const vec3 NORMALS[6] = vec3[](vec3(1.0, 0.0, 0.0), vec3(-1.0, 0.0, 0.0), vec3(0.0, 1.0, 0.0),
                               vec3(0.0, -1.0, 0.0), vec3(0.0, 0.0, 1.0), vec3(0.0, 0.0, -1.0));
const vec3 TAN1[6] = vec3[](vec3(0.0, 1.0, 0.0), vec3(0.0, 1.0, 0.0), vec3(1.0, 0.0, 0.0),
                            vec3(1.0, 0.0, 0.0), vec3(1.0, 0.0, 0.0), vec3(1.0, 0.0, 0.0));
const vec3 TAN2[6] = vec3[](vec3(0.0, 0.0, 1.0), vec3(0.0, 0.0, 1.0), vec3(0.0, 0.0, 1.0),
                            vec3(0.0, 0.0, 1.0), vec3(0.0, 1.0, 0.0), vec3(0.0, 1.0, 0.0));
// corner order of the two triangles of a face: diagonal 0-2, diagonal 1-3, and both with the other winding
// (faces whose tangent cross product points inwards: west, up, north)
const int ORDER[24] = int[](0, 1, 2, 0, 2, 3,  1, 2, 3, 1, 3, 0,  0, 2, 1, 0, 3, 2,  1, 3, 2, 1, 0, 3);
const int REVERSED[6] = int[](0, 12, 12, 0, 0, 12);

// cell of a face record: chunk-local index (17 bits) | direction << 17 | chunk << 20
vec3 recordCell(uint rec) {
    uint p = rec & 0x1FFFFu;
    uint ch = rec >> 20;
    return vec3(float((ch & 63u) * 32u + (p & 31u)) - f.zone.x,
                float(p >> 10),
                float((ch >> 6) * 32u + ((p >> 5) & 31u)) - f.zone.y);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.zyx + 31.32);
    return fract((p.x + p.y) * p.z);
}

float noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 u = fract(p);
    u = u * u * (3.0 - 2.0 * u);
    return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
               mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x), u.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 5; ++i) {
        v += a * noise2(p);
        p = p * 2.03 + vec2(17.1, 9.2);
        a *= 0.5;
    }
    return v;
}

vec3 skyColour(vec3 dir) {
    float h = max(dir.y, 0.0);
    vec3 c = mix(f.skyHorizon.rgb, f.skyTop.rgb, pow(h, 0.55));
    float s = max(dot(dir, f.sunDir.xyz), 0.0);
    c += f.sunColor.rgb * (pow(s, 900.0) * 6.0 + pow(s, 12.0) * 0.18);
    if (dir.y < 0.0)      // below the horizon there is only deep sea
        c = mix(f.skyHorizon.rgb, vec3(0.004, 0.045, 0.16), clamp(-dir.y * 4.0, 0.0, 1.0));
    return c;
}

vec3 withFog(vec3 col, vec3 pos) {
    vec3 d = pos - f.camPos.xyz;
    float dist = length(d);
    float fog = 1.0 - exp(-dist * f.skyHorizon.w);
    vec3 fc = d.y > 0.0 ? mix(f.skyHorizon.rgb, skyColour(normalize(d)), 0.35) : f.skyHorizon.rgb;
    return mix(col, fc, clamp(fog, 0.0, 1.0));
}

vec3 finish(vec3 c) {
    c *= f.sunColor.w;
    c = clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);    // ACES fit
    return pow(c, vec3(1.0 / 2.2));
}

float waveHeight(vec2 p, float t) {
    return 0.045 * sin(p.x * 0.55 + t * 1.2) + 0.035 * sin(p.y * 0.8 - t * 0.9 + p.x * 0.2)
         + 0.05 * (noise2(p * 0.45 + vec2(t * 0.12, t * 0.07)) - 0.5)
         + 0.025 * (noise2(p * 1.7 - vec2(t * 0.3, -t * 0.21)) - 0.5);
}

vec3 waveNormal(vec2 p, float t) {
    float e = 0.12;
    float h = waveHeight(p, t);
    return normalize(vec3(h - waveHeight(p + vec2(e, 0.0), t), e * 1.4, h - waveHeight(p + vec2(0.0, e), t)));
}

// colour of a water surface: depth (blocks of water below) tints it from shallow to deep, the sky reflects at
// grazing angles, the sun glints, and shallow water foams
void shadeWater(vec3 pos, vec3 n, vec3 V, float depth, vec3 shallow, vec3 deep, float top, out vec4 outColor) {
    float dk = 1.0 - exp(-depth * 0.3);
    vec3 base = mix(shallow, deep, dk);
    float ndl = max(dot(n, f.sunDir.xyz), 0.0);
    vec3 col = base * (f.sunColor.rgb * (0.35 + 0.65 * ndl) * 0.55 + f.skyTop.rgb * f.skyTop.w * 0.6);
    float fres = 0.02 + 0.98 * pow(1.0 - max(dot(n, V), 0.0), 5.0);
    col = mix(col, skyColour(reflect(-V, n)), fres * 0.8);
    float spec = pow(max(dot(reflect(-f.sunDir.xyz, n), V), 0.0), 220.0);
    col += f.sunColor.rgb * spec * 2.5;
    float foam = top * (1.0 - smoothstep(0.05, 0.85, depth))
               * (0.45 + 0.55 * noise2(pos.xz * 1.9 + f.camPos.w * f.zone.w * 0.5));
    col = mix(col, vec3(0.92, 0.96, 0.97), clamp(foam, 0.0, 1.0) * 0.7);
    float alpha = clamp(mix(0.5, 0.97, dk) + fres * 0.3 + foam * 0.4, 0.0, 1.0);
    outColor = vec4(finish(withFog(col, pos)), alpha);
}
