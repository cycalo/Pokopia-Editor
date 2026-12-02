// Game models of placed objects (gui/models3d.py): per vertex the model's own data, per instance where it stands.
layout(location = 0) in vec3 a_pos;      // model space in blocks: x / z centred, y from the bottom
layout(location = 1) in vec4 a_normal;   // xyz * 0.5 + 0.5
layout(location = 2) in vec2 a_uv;
layout(location = 3) in uint a_layer;
layout(location = 4) in vec3 i_base;     // zone-local footprint centre, bottom
layout(location = 5) in vec2 i_turn;     // cos, sin of the turn about y
layout(location = 6) in vec4 i_tint;     // sRGB

layout(location = 0) out vec3 v_pos;
layout(location = 1) out vec3 v_normal;
layout(location = 2) out vec2 v_uv;
layout(location = 3) flat out float v_layer;
layout(location = 4) flat out vec3 v_base;
layout(location = 5) flat out vec3 v_tint;

vec3 turn(vec3 p) {
    return vec3(p.x * i_turn.x - p.z * i_turn.y, p.y, p.x * i_turn.y + p.z * i_turn.x);
}

void main() {
    v_pos = i_base + turn(a_pos);
    v_normal = turn(a_normal.xyz * 2.0 - 1.0);
    v_uv = a_uv;
    v_layer = float(a_layer);
    v_base = i_base;
    v_tint = pow(i_tint.rgb, vec3(2.2));
    gl_Position = f.viewProj * vec4(v_pos, 1.0);
}
