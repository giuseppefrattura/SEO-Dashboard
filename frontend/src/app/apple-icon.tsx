import { ImageResponse } from "next/og";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

export default function AppleIcon() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background: "linear-gradient(135deg, #4f46e5 0%, #312e81 100%)",
          borderRadius: 38,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            gap: 14,
            padding: 20,
          }}
        >
          <div
            style={{
              width: 20,
              height: 44,
              background: "rgba(255,255,255,0.75)",
              borderRadius: 6,
            }}
          />
          <div
            style={{
              width: 20,
              height: 70,
              background: "rgba(255,255,255,0.9)",
              borderRadius: 6,
            }}
          />
          <div
            style={{
              width: 20,
              height: 98,
              background: "#34d399",
              borderRadius: 6,
            }}
          />
        </div>
      </div>
    ),
    { ...size }
  );
}
