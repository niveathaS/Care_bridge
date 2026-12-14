
import { useState } from "react";
import "./CommunicationBoard.css";

const cards = [
    {
        id: "hungry",
        label: "I am Hungry",
        image: "/images/communication/hungry.png",
    },
    {
        id: "water",
        label: "I Need Water",
        image: "/images/communication/water.png",
    },
    {
        id: "toilet",
        label: "I Need the Toilet",
        image: "/images/communication/toilet.png",
    },
    {
        id: "position",
        label: "Change My Position",
        image: "/images/communication/change-position.png",
    },
    {
        id: "help",
        label: "I Need Help",
        image: "/images/communication/help.png",
    },
    {
        id: "uncomfortable",
        label: "I Am Uncomfortable",
        image: "/images/communication/uncomfortable.png",
    },
];

function CommunicationBoard({ patientId, onRequest }) {
    const [pending, setPending] = useState(null);

    const confirmRequest = () => {
        if (!pending) return;

        const request = {
            patientId,
            requestId: pending.id,
            message: pending.label,
            createdAt: new Date().toISOString(),
        };

        onRequest?.(request);
        setPending(null);
    };

    return (
        <section className="communication-section">
            <div className="communication-heading">
                <div>
                    <h2>Patient Communication</h2>
                    <p>Select a picture to communicate a need.</p>
                </div>
                <span className="communication-status">Communication Board</span>
            </div>

            <div className="communication-grid">
                {cards.map((card) => (
                    <button
                        type="button"
                        key={card.id}
                        className={`communication-card ${pending?.id === card.id ? "selected" : ""
                            }`}
                        onClick={() => setPending(card)}
                        aria-pressed={pending?.id === card.id}
                    >
                        <img src={card.image} alt="" />
                        <span>{card.label}</span>
                    </button>
                ))}
            </div>

            {pending && (
                <div className="communication-confirm">
                    <p>
                        Confirm this request: <strong>{pending.label}</strong>?
                    </p>
                    <div className="communication-actions">
                        <button type="button" onClick={confirmRequest}>
                            Confirm Request
                        </button>
                        <button type="button" onClick={() => setPending(null)}>
                            Cancel
                        </button>
                    </div>
                </div>
            )}
        </section>
    );
}

export default CommunicationBoard;
