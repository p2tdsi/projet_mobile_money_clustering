import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Vitrine } from './vitrine/vitrine';

@Component({
  selector: 'app-root',
  imports: [CommonModule, Vitrine],
  templateUrl: './app.html',
  styleUrl: './app.css'
})
export class App {
  utilisateur: { id_role: string; nom_role: string } | null = null;

  onConnexion(user: { id_role: string; nom_role: string }) {
    this.utilisateur = user;
  }
}
