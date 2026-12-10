// Block faces: one instance per face record (gui/mesh3d.py), six vertices each.
layout(location = 0) in uint a_rec;
layout(location = 1) in uint a_info;      // ao | cell << 8

layout(binding = 1) uniform sampler2D lut;   // 2048 x 4, row 0: texture layer of each block id (r + g * 256), paint
                                             // blend (b: 0 dark, 100 mid, 200 light block), a: 1 if it takes
                                             // paint; row 3: the game's paint shades

layout(location = 0) out vec3 v_uvl;
layout(location = 1) out vec3 v_normal;
layout(location = 2) out float v_ao;
layout(location = 3) out vec3 v_pos;
layout(location = 4) out float v_shade;
layout(location = 5) out vec4 v_paint;       // rgb: linear paint colour, a: detail kept (0 = not painted)

const float AO_LIGHT[4] = float[](1.0, 0.72, 0.52, 0.36);

void main() {
    uint dir = (a_rec >> 17) & 7u;
    vec3 cell = recordCell(a_rec);
    uint ao = a_info & 255u;
    uint bid = (a_info >> 8) & 0x7FFu;
    float o0 = float(ao & 3u);
    float o1 = float((ao >> 2) & 3u);
    float o2 = float((ao >> 4) & 3u);
    float o3 = float((ao >> 6) & 3u);
    int sel = (o0 + o2 < o1 + o3 ? 6 : 0) + REVERSED[dir];
    int k = ORDER[sel + gl_VertexIndex];
    float a = (k == 1 || k == 2) ? 1.0 : 0.0;
    float b = (k >= 2) ? 1.0 : 0.0;
    vec3 n = NORMALS[dir];
    vec3 pos = cell + max(n, vec3(0.0)) + a * TAN1[dir] + b * TAN2[dir];

    vec2 uv;
    if (dir == 0u) uv = vec2(1.0 - b, 1.0 - a);
    else if (dir == 1u) uv = vec2(b, 1.0 - a);
    else if (dir == 2u) uv = vec2(a, b);
    else if (dir == 3u) uv = vec2(a, 1.0 - b);
    else if (dir == 4u) uv = vec2(a, 1.0 - b);
    else uv = vec2(1.0 - a, 1.0 - b);
    vec4 l = texelFetch(lut, ivec2(int(bid), 0), 0);
    float base = floor(l.r * 255.0 + 0.5) + floor(l.g * 255.0 + 0.5) * 256.0;
    float face = dir == 2u ? 0.0 : (dir == 3u ? 2.0 : 1.0);

    v_uvl = vec3(uv, base + face);
    v_normal = n;
    float occ = k == 0 ? o0 : (k == 1 ? o1 : (k == 2 ? o2 : o3));
    v_ao = AO_LIGHT[int(occ)];
    v_pos = pos;
    v_shade = 0.93 + 0.14 * hash13(cell + vec3(0.37, 0.11, 0.73));
    // painted building blocks keep a paint colour 1-18 in cell bits 11-15
    uint paint = (a_info >> 19) & 31u;
    v_paint = vec4(0.0);
    if (paint >= 1u && paint <= 18u && l.a > 0.0) {
        // the game's shade for this block: deep (dark blocks) .. mid .. pastel (light blocks), see paint_blend
        vec3 mid = texelFetch(lut, ivec2(int(paint), 3), 0).rgb;
        vec3 deep = texelFetch(lut, ivec2(int(paint) + 32, 3), 0).rgb;
        float u = floor(l.b * 255.0 + 0.5) / 100.0;
        vec3 light = min(mid * 1.05, vec3(1.0)) * 0.65 + vec3(0.35);
        vec3 c = u <= 1.0 ? mix(deep, mid, u) : mix(mid, light, u - 1.0);
        v_paint = vec4(pow(c, vec3(2.2)), mix(0.3, 0.7, clamp(u, 0.0, 1.0)));   // a: texture detail kept (dark blocks look smooth)
    }
    gl_Position = f.viewProj * vec4(pos, 1.0);
}
