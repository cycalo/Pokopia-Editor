// Game models of placed objects (gui/models3d.py): per vertex the model's own data, per instance where it stands.
layout(location = 0) in vec3 a_pos;      // model space in blocks: x / z centred, y from the bottom
layout(location = 1) in vec4 a_normal;   // xyz * 0.5 + 0.5, w * 255 = paint parts (0, 2 or 3)
layout(location = 2) in vec2 a_uv;
layout(location = 3) in uint a_layer;    // texture layer | paint mask layer << 16
layout(location = 4) in vec3 i_base;     // zone-local footprint centre, bottom
layout(location = 5) in vec2 i_turn;     // cos, sin of the turn about y
layout(location = 6) in vec4 i_tint;     // sRGB
layout(location = 7) in vec4 i_paint1;   // sRGB colour of paint part 1 (alpha 0 = the item's own colour)
layout(location = 8) in vec4 i_paint2;
layout(location = 9) in vec4 i_paint3;

layout(location = 0) out vec3 v_pos;
layout(location = 1) out vec3 v_normal;
layout(location = 2) out vec2 v_uv;
layout(location = 3) flat out vec3 v_layer;      // texture layer, paint mask layer, paint parts
layout(location = 4) flat out vec3 v_base;
layout(location = 5) flat out vec3 v_tint;
layout(location = 6) flat out vec4 v_paint1;
layout(location = 7) flat out vec4 v_paint2;
layout(location = 8) flat out vec4 v_paint3;

vec3 turn(vec3 p) {
    return vec3(p.x * i_turn.x - p.z * i_turn.y, p.y, p.x * i_turn.y + p.z * i_turn.x);
}

void main() {
    v_pos = i_base + turn(a_pos);
    v_normal = turn(a_normal.xyz * 2.0 - 1.0);
    v_uv = a_uv;
    v_layer = vec3(float(a_layer & 0xFFFFu), float(a_layer >> 16u), floor(a_normal.w * 255.0 + 0.5));
    v_base = i_base;
    v_tint = pow(i_tint.rgb, vec3(2.2));
    v_paint1 = i_paint1;
    v_paint2 = i_paint2;
    v_paint3 = i_paint3;
    gl_Position = f.viewProj * vec4(v_pos, 1.0);
}
