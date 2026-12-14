"use strict";

// Меню на узких экранах
const burger = document.querySelector("[data-burger]");
const menu = document.querySelector("[data-menu]");
if (burger && menu) {
  burger.addEventListener("click", () => {
    const open = menu.classList.toggle("is-open");
    burger.setAttribute("aria-expanded", String(open));
  });
}

// Подтверждение необратимых действий
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });
});

// Размер файла проверяется до отправки
document.querySelectorAll("input[type=file][data-max]").forEach((input) => {
  input.addEventListener("change", () => {
    const file = input.files[0];
    const large = file && file.size > Number(input.dataset.max);
    input.setCustomValidity(large ? "Файл больше 5 МБ" : "");
    input.reportValidity();
  });
});

// Предварительный расчёт стоимости. Окончательную сумму считает сервер
const calc = document.querySelector("[data-calc]");
if (calc) {
  const output = calc.querySelector("[data-sum]");
  const update = () => {
    const price = Number(calc.program.selectedOptions[0].dataset.price);
    const people = Number(calc.people.value);
    if (!price || !Number.isInteger(people) || people < 1 || people > 100) {
      output.textContent = "Выберите программу и число обучающихся, чтобы увидеть стоимость.";
      return;
    }
    const percent = people >= 10 ? 15 : people >= 5 ? 10 : 0;
    const total = Math.floor((price * people * (100 - percent)) / 100);
    const discount = percent ? `, скидка для группы ${percent} %` : "";
    output.textContent = `Стоимость: ${total.toLocaleString("ru-RU")} ₽${discount}`;
  };
  calc.addEventListener("input", update);
  update();
}
