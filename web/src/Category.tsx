// The category is decided in Python. A likely scam gets the pink pen so it can't be missed.
export default function Category({ name }: { name: string }) {
  return <span className="category">{name === "Likely scam" ? <span className="hl">{name}</span> : name}</span>;
}
