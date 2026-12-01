import { useState } from "react";
import type { Destination } from "../types";

export default function DestinationPhoto({
  destination,
  eager = false,
}: {
  destination: Destination;
  eager?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  // Catalogue URLs used an obsolete hostname; keep Wikimedia source paths.
  const url = destination.image_url?.replace(
    "https://thumb.wikimedia.org/",
    "https://upload.wikimedia.org/",
  );
  return (
    <div
      className={`destination-photo${failed || !url ? " photo-fallback" : ""}`}
    >
      {url && !failed ? (
        <img
          src={url}
          alt={`${destination.name}, ${destination.country}`}
          loading={eager ? "eager" : "lazy"}
          onError={() => setFailed(true)}
        />
      ) : (
        <>
          <span aria-hidden="true">◈</span>
          <span>{destination.name}</span>
        </>
      )}
    </div>
  );
}
