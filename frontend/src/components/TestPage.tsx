// La pagina Test: il banco di prova.
//
// Non e' una pagina del lavoro — le altre si leggono, questa si usa mentre si
// scrive — ed e' il posto dove si guarda una cosa da sola, prima di metterla
// dove va. Per questo sta per ultima nella barra, dopo Goal, e non ha viste:
// `?period=test` e basta.
//
// Per ora e' vuota: il confronto fra i testi di Claude e quelli del modello di
// casa, che ci stava, e' stato tolto insieme al ciclo che li scriveva.
import { SideBar } from "./SideBar";

export function TestPage() {
  return (
    <>
      <SideBar current="test" />
      <main className="page">
        <div className="day-header">
          <div className="day-title">
            <h1>Test</h1>
          </div>
        </div>
      </main>
    </>
  );
}
