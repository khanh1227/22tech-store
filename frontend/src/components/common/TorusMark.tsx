import torusLogo from "../../assets/torus-vortex-bright.png";

type TorusMarkProps = {
  size?: number;
};

export function TorusMark({ size = 36 }: TorusMarkProps) {
  return (
    <span className="torus-mark-frame" style={{ width: size, height: size }} aria-hidden="true">
      <img
        className="torus-glow"
        src={torusLogo}
        width={size}
        height={size}
        alt=""
        decoding="async"
      />
      <img
        className="torus-mark"
        src={torusLogo}
        width={size}
        height={size}
        alt=""
        decoding="async"
      />
    </span>
  );
}
