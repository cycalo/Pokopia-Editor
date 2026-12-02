// Item icons standing on the map: furniture and small things turn to face the camera, plants are two crossed
// cards. One instance per card, six vertices.
layout(location = 0) in vec3 a_base;     // bottom centre, zone-local
layout(location = 1) in vec2 a_size;     // width, height
layout(location = 2) in vec4 a_uv;       // atlas rectangle: u0, v0 (top), u1, v1 (bottom)
layout(location = 3) in vec4 a_tint;
layout(location = 4) in uint a_mode;     // 0 faces the camera, 1 and 2 the two halves of a cross

layout(location = 0) out vec2 v_uv;
layout(location = 1) out vec3 v_pos;
layout(location = 2) flat out vec3 v_base;
layout(location = 3) flat out vec3 v_tint;

void main() {
    int k = ORDER[gl_VertexIndex];
    float a = (k == 1 || k == 2) ? 1.0 : 0.0;
    float b = (k >= 2) ? 1.0 : 0.0;
    vec3 right;
    if (a_mode == 0u) {
        vec2 d = f.camPos.xz - a_base.xz;
        float l = length(d);
        d = l > 1e-4 ? d / l : vec2(0.0, 1.0);
        right = vec3(d.y, 0.0, -d.x);
    } else if (a_mode == 1u) {
        right = vec3(0.7071, 0.0, 0.7071);
    } else {
        right = vec3(0.7071, 0.0, -0.7071);
    }
    vec3 p = a_base + right * ((a - 0.5) * a_size.x) + vec3(0.0, b * a_size.y, 0.0);
    v_uv = vec2(mix(a_uv.x, a_uv.z, a), mix(a_uv.w, a_uv.y, b));
    v_pos = p;
    v_base = a_base;
    v_tint = pow(a_tint.rgb, vec3(2.2));
    gl_Position = f.viewProj * vec4(p, 1.0);
}
