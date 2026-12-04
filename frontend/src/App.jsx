import { useEffect, useState } from "react";
import { fetchProducts } from "./api.js";

export default function App() {
  const [products, setProducts] = useState([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [firstNumber, setFirstNumber] = useState("");
  const [secondNumber, setSecondNumber] = useState("");
  const [calculationResult, setCalculationResult] = useState("");
  const [calculationError, setCalculationError] = useState("");

  function logCalculation(operation, first, second, result) {
    if (operation === "add") {
      console.log(`Addition: ${first} + ${second} = ${result}`);
      return;
    }

    if (operation === "subtract") {
      console.log(`Subtraction: ${first} - ${second} = ${result}`);
    }
  }

  function calculate(operation) {
    if (firstNumber.trim() === "" || secondNumber.trim() === "") {
      const message = "Enter both numbers to calculate.";
      console.warn(`[Calculator] ${message}`);
      setCalculationError(message);
      setCalculationResult("");
      return;
    }

    const first = Number(firstNumber);
    const second = Number(secondNumber);
    if (!Number.isFinite(first) || !Number.isFinite(second)) {
      const message = "Enter valid numbers.";
      console.warn(`[Calculator] ${message}`, { firstNumber, secondNumber });
      setCalculationError(message);
      setCalculationResult("");
      return;
    }

    if (operation === "divide" && second === 0) {
      const message = "Cannot divide by zero.";
      console.error(`[Calculator] ${message}`);
      setCalculationError(message);
      setCalculationResult("");
      return;
    }

    const result = {
      add: first + second,
      subtract: first - second,
      multiply: first * second,
      divide: first / second,
    }[operation];

    if (!Number.isFinite(result)) {
      const message = "The result is outside the supported numeric range.";
      console.error(`[Calculator] ${message}`, { operation, first, second });
      setCalculationError(message);
      setCalculationResult("");
      return;
    }

    logCalculation(operation, first, second, result);
    setCalculationError("");
    setCalculationResult(String(result));
  }

  function updateNumber(setNumber, value) {
    setNumber(value);
    setCalculationError("");
    setCalculationResult("");
  }

  useEffect(() => {
    let isMounted = true;

    async function loadProducts() {
      try {
        setIsLoading(true);
        const result = await fetchProducts(searchTerm);
        if (isMounted) {
          setProducts(result);
          setErrorMessage("");
        }
      } catch (error) {
        if (isMounted) {
          setErrorMessage(error.message);
        }
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    }

    loadProducts();
    return () => {
      isMounted = false;
    };
  }, [searchTerm]);

  return (
    <main style={{ fontFamily: "Arial, sans-serif", margin: "2rem auto", maxWidth: 900, padding: "0 1rem" }}>
      <h1>Reliance Digital – Store Operations</h1>
      <p>Product catalogue and inventory overview</p>

      <section aria-labelledby="calculator-heading" style={{ margin: "2rem 0" }}>
        <h2 id="calculator-heading">Calculator</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", alignItems: "end" }}>
          <label>
            First number
            <input
              aria-label="First number"
              type="number"
              step="any"
              value={firstNumber}
              onChange={(event) => updateNumber(setFirstNumber, event.target.value)}
              style={{ display: "block", marginTop: "0.35rem", padding: "0.6rem" }}
            />
          </label>
          <label>
            Second number
            <input
              aria-label="Second number"
              type="number"
              step="any"
              value={secondNumber}
              onChange={(event) => updateNumber(setSecondNumber, event.target.value)}
              style={{ display: "block", marginTop: "0.35rem", padding: "0.6rem" }}
            />
          </label>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.75rem" }}>
          <button type="button" onClick={() => calculate("add")}>Add (+)</button>
          <button type="button" onClick={() => calculate("subtract")}>Subtract (-)</button>
          <button type="button" onClick={() => calculate("multiply")}>Multiply (×)</button>
          <button type="button" onClick={() => calculate("divide")}>Divide (÷)</button>
        </div>
        {calculationError && <p role="alert">{calculationError}</p>}
        {calculationResult !== "" && (
          <p aria-live="polite">
            Result: <output>{calculationResult}</output>
          </p>
        )}
      </section>

      <label htmlFor="product-search">Search products</label>
      <input
        id="product-search"
        value={searchTerm}
        onChange={(event) => setSearchTerm(event.target.value)}
        placeholder="Search by product name"
        style={{ display: "block", margin: "0.5rem 0 1.5rem", padding: "0.6rem", width: "min(100%, 360px)" }}
      />

      {isLoading && <p>Loading products...</p>}
      {errorMessage && <p role="alert">{errorMessage}</p>}

      {!isLoading && !errorMessage && (
        <table cellPadding="10" style={{ borderCollapse: "collapse", width: "100%" }}>
          <thead>
            <tr>
              <th align="left">Product</th>
              <th align="left">Category</th>
              <th align="right">Price (INR)</th>
              <th align="right">Available stock</th>
            </tr>
          </thead>
          <tbody>
            {products.map((product) => (
              <tr key={product.id} style={{ borderTop: "1px solid #ddd" }}>
                <td>{product.name}</td>
                <td>{product.category}</td>
                <td align="right">{product.price.toLocaleString("en-IN")}</td>
                <td align="right">{product.stock_quantity}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {!isLoading && !errorMessage && products.length === 0 && <p>No products found.</p>}
    </main>
  );
}
