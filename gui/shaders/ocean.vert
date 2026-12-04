// The sea around the island data, out to the horizon: a large square at the sea surface under the camera
// (instance 0), and a sea floor a few blocks below it (instance 1) seen through the island's own water at its edge.
layout(location = 0) out vec3 v_pos;
layout(location = 1) flat out float v_floor;

void main() {
    int k = ORDER[gl_VertexIndex];
    float a = (k == 1 || k == 2) ? 1.0 : 0.0;
    float b = (k >= 2) ? 1.0 : 0.0;
    float r = 6000.0;
    v_floor = float(gl_InstanceIndex);
    vec3 p = vec3(f.camPos.x + (a * 2.0 - 1.0) * r, f.zone.z - v_floor * 6.0, f.camPos.z + (b * 2.0 - 1.0) * r);
    v_pos = p;
    gl_Position = f.viewProj * vec4(p, 1.0);
}
